#!/usr/bin/env bash
# Run the documented UniXNU kernel sequence for this device.
#
# Same steps as .github/workflows/kernel.yml, for a host that already has Xcode:
#   ./tools/build-kernel.sh [--os PROFILE] [--unixnu DIR] [--device DIR]
#
# Measured limits of this exact sequence are in tools/HOST-BUILD.md.
set -euo pipefail

OS_PROFILE="${UNIXNU_OS:-ios-27.3-24C69}"
UNIXNU_DIR="${UNIXNU_DIR:-../UniXNU}"
DEVICE_DIR="${DEVICE_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

while [ $# -gt 0 ]; do
  case "$1" in
    --os) OS_PROFILE="$2"; shift 2 ;;
    --unixnu) UNIXNU_DIR="$2"; shift 2 ;;
    --device) DEVICE_DIR="$2"; shift 2 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

need() { command -v "$1" >/dev/null || { echo "missing host tool: $1 ($2)" >&2; exit 1; }; }
need git 'Xcode command line tools or Homebrew'
need python3 'python.org or Homebrew, 3.11 or newer'
need make 'Xcode command line tools'
need cmake 'brew install cmake'
need ninja 'brew install ninja'
need dtc 'brew install dtc'
need mformat 'brew install mtools'
need unifdef 'brew install unifdef'
need compression_tool 'macOS /usr/bin/compression_tool'
need xcrun 'Xcode'
xcrun --find migcom >/dev/null || { echo 'migcom missing; install Xcode 26.x' >&2; exit 1; }
xcrun --find iig >/dev/null || { echo 'iig missing; install Xcode 26.x' >&2; exit 1; }

if [ ! -f "$UNIXNU_DIR/unixnu" ]; then
  echo "UniXNU checkout not found at $UNIXNU_DIR (clone https://github.com/UniXNU/UniXNU and pass --unixnu)" >&2
  exit 1
fi

DEFCONFIG=$(python3 - "$DEVICE_DIR/board.toml" <<'PY'
import sys, tomllib
try:
    import tomllib as t
except ModuleNotFoundError:
    import tomli as t
print(t.load(open(sys.argv[1], 'rb'))['kernel']['defconfig'])
PY
)

run() { echo "+ $*" >&2; "$@"; }

cd "$UNIXNU_DIR"
run ./unixnu defconfig "$DEFCONFIG" -D "$DEVICE_DIR"
run ./unixnu fetch -D "$DEVICE_DIR" --os "$OS_PROFILE"
run ./unixnu status -D "$DEVICE_DIR" --os "$OS_PROFILE" --json
run ./unixnu ipsw info -D "$DEVICE_DIR" --os "$OS_PROFILE"
run ./unixnu ipsw fetch -D "$DEVICE_DIR" --os "$OS_PROFILE" KernelCache DeviceTree StaticTrustCache
run ./unixnu tree -D "$DEVICE_DIR" --os "$OS_PROFILE"
run ./unixnu build kernel -D "$DEVICE_DIR" --os "$OS_PROFILE"

WORK="out/$(python3 -c "import tomllib,sys;print(tomllib.load(open('$DEVICE_DIR/board.toml','rb'))['board']['name'])")/$OS_PROFILE/${DEFCONFIG%_defconfig}"
echo
echo "kernel:  $WORK/kernel/kernel.macho"
echo "logs:    $WORK/logs/"
echo "anchors: shasum -a 256 out/ipsw/*/kernelcache.decompressed"
