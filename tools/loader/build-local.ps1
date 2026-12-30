# Build the pandora-loader image on Windows without the CI, so a boot-args or source change
# can be tested in about a minute.
#
# The CI (workflows/loader.yml) stays authoritative: it compiles with the LLVM release and
# the sources as committed. This script exists because every hardware iteration through CI
# costs a full kernel build. It uses zig as the cross compiler.
#
#   .\tools\loader\build-local.ps1 -Payload out\loader\payload-4k-v.bin -Output out\loader\loader-4k-v-boot.img
param(
    [Parameter(Mandatory = $true)][string]$Payload,
    [Parameter(Mandatory = $true)][string]$Output,
    [string]$Logo = ''
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$build = Join-Path $root 'out\loader\build'
New-Item -ItemType Directory -Force -Path $build | Out-Null

$zig = (python -c "import ziglang,os;print(os.path.join(os.path.dirname(ziglang.__file__),'zig.exe'))").Trim()
if (-not (Test-Path $zig)) { throw 'zig is missing: pip install ziglang' }

$flags = @('-target', 'aarch64-freestanding', '-O2', '-ffreestanding', '-fno-builtin', '-nostdlib',
    '-fno-pic', '-fno-stack-protector', '-mgeneral-regs-only', '-mstrict-align', '-Wall', '-Wextra')

$payloadPath = (Resolve-Path $Payload).Path
$logoPath = if ($Logo) { (Resolve-Path $Logo).Path } else { Join-Path $root 'out\loader\logo.bin' }
if (-not (Test-Path $logoPath)) { Set-Content -Path $logoPath -Value '' -NoNewline -Encoding ascii }

# start.S issues `smc #0`, which the assembler here rejects without an EL3 feature; the
# equivalent encoding assembles anywhere. The file itself is never modified.
$start = (Get-Content (Join-Path $PSScriptRoot 'start.S') -Raw) -replace '(?m)^(\s*)smc\s+#0', '$1.inst 0xd4000003'
$startPath = Join-Path $build 'start.local.S'
[System.IO.File]::WriteAllText($startPath, $start, (New-Object System.Text.UTF8Encoding($false)))

# .incbin needs a quoted path and PowerShell strips the quotes from -D arguments, so the
# paths go into copies of the sources instead.
foreach ($pair in @(@('payload.S', 'PAYLOAD', $payloadPath), @('logo.S', 'LOGO', $logoPath))) {
    $src = (Get-Content (Join-Path $PSScriptRoot $pair[0]) -Raw).Replace(".incbin $($pair[1])",
        ".incbin `"$($pair[2] -replace '\\', '/')`"")
    [System.IO.File]::WriteAllText((Join-Path $build ($pair[0] -replace '\.S$', '.local.S')), $src,
        (New-Object System.Text.UTF8Encoding($false)))
}

$objs = @()
foreach ($name in @('start.local.S', 'payload.local.S', 'logo.local.S', 'loader.c')) {
    $src = if ($name.EndsWith('.S')) { Join-Path $build $name } else { Join-Path $PSScriptRoot $name }
    $obj = Join-Path $build ($name -replace '\.(S|c)$', '.o')
    & $zig cc @flags -c $src -o $obj
    if ($LASTEXITCODE -ne 0) { throw "$name failed to compile" }
    $objs += $obj
}

$elf = Join-Path $build 'loader.elf'
$linkArgs = @('cc', '-target', 'aarch64-freestanding', '-nostdlib',
    "-Wl,-T,$(Join-Path $PSScriptRoot 'loader.ld')", '-Wl,--build-id=none') + $objs + @('-o', $elf)
# ld.lld warns that the entry symbol is missing; the Image format enters at offset 0 and the
# stub's first instruction branches to the real entry, so the warning is expected.
$ErrorActionPreference = 'Continue'
$linkLog = & $zig @linkArgs 2>&1
$ErrorActionPreference = 'Stop'
$linkLog | Where-Object { $_ -notmatch 'cannot find entry symbol' } | ForEach-Object { $_ }
if (-not (Test-Path $elf)) { throw 'link failed' }

$image = Join-Path $root 'out\loader\Image-local'
& $zig objcopy -O binary $elf $image
if ($LASTEXITCODE -ne 0) { throw 'objcopy failed' }

# The arm64 Image header must describe the whole file, payload included.
$fix = Join-Path $build 'fix-image-size.py'
$fixBody = @(
    'import struct, sys',
    'path = sys.argv[1]',
    'image = bytearray(open(path, ''rb'').read())',
    'if image[0x38:0x3c] != b''ARM\x64'':',
    '    raise SystemExit(''no arm64 Image magic at 0x38'')',
    'struct.pack_into(''<Q'', image, 16, len(image))',
    'open(path, ''wb'').write(image)',
    'print(''Image %d bytes, image_size patched'' % len(image))'
) -join "`n"
Set-Content -Path $fix -Value $fixBody -Encoding ascii
python $fix $image
if ($LASTEXITCODE -ne 0) { throw 'image header fix failed' }

python (Join-Path $PSScriptRoot 'mkbootimg_v4.py') $image $Output
if ($LASTEXITCODE -ne 0) { throw 'mkbootimg failed' }
$f = Get-Item $Output
'{0} {1:N0} B  sha256={2}' -f $f.Name, $f.Length, (Get-FileHash $Output -Algorithm SHA256).Hash
