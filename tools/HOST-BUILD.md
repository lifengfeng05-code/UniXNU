# Host kernel build (macOS)

`tools/build-kernel.sh` runs the same sequence as `.github/workflows/kernel.yml` on any
macOS host that has Xcode 26.x and the tools from the build-environment page. It exists so
the kernel work can continue when the GitHub-hosted `macos-26` runner is not available for
the account.

## Requirements

| Tool | Install |
| --- | --- |
| Xcode 26.x (needs `migcom` and `iig`) | App Store or developer.apple.com |
| Python 3.11+ | python.org or `brew install python` |
| `git`, `make` | Xcode command line tools |
| `cmake`, `ninja`, `dtc`, `mtools`, `unifdef` | `brew install cmake ninja dtc mtools unifdef` |
| `compression_tool` | shipped with macOS in `/usr/bin` |
| disk | at least 60 GiB free for tree, objects and the decoded kernel collection |
| memory | 32 GiB recommended; the XNU build uses one job per core |

## Run

```sh
git clone --recurse-submodules https://github.com/UniXNU/UniXNU
git clone --recurse-submodules https://github.com/lifengfeng05-code/UniXNU UniXNU-pandora
cd UniXNU-pandora
tools/build-kernel.sh --unixnu ../UniXNU
```

The script stops at the first failing command and names it. Then read the first failing
step's log, in this order:

1. `out/pandora/ios-27.3-24C69/pandora_ipados27/logs/kernel-bootstrap.log` — the first pass
   that only produces compile records and kernel headers.
2. `out/pandora/ios-27.3-24C69/pandora_ipados27/logs/archive-*.log` — the static libraries in
   `[kernel] archives` order.
3. `out/pandora/ios-27.3-24C69/pandora_ipados27/logs/kernel.log` — XNU compile and link.
4. `out/pandora/ios-27.3-24C69/pandora_ipados27/logs/prelink.log` — collection assembly.

## What the first successful run gives you

```sh
shasum -a 256 out/ipsw/*/kernelcache.decompressed
```

That digest is `[kernel.prelink] kernelcache_sha256` in
`os-profiles/ios-27.3-24C69/profile.toml`. `early_security_init` and the `[root]` volume
identity follow from the same run.

## Current state of the CI route

The GitHub-hosted `macos-26` job is queued for this account for more than ten minutes while
an `ubuntu-latest` job of the same repository finishes in under a minute, and one attempt
was cancelled before a runner was assigned. Confirm the account's macOS minutes under
<https://github.com/settings/billing> before relying on the workflow.
