#!/usr/bin/env bash
# Build pandora's boot image on a Mac, without GitHub Actions.
#
# Use this when the repository's Actions are disabled, or when you want the image faster
# than a hosted runner allows. It runs the same four steps as .github/workflows/firmware.yml
# and leaves boot.img under the UniXNU work directory.
#
# Usage:
#   tools/build-bootimg.sh --seed 00000001 [--uefi /path/to/uefi-sheng] [--device /path/to/this/repo]
#
# Requirements on the host: Xcode command line tools, python3, git, dtc, mtools, and
# clang/ld.lld/llvm-objcopy for EDK II (an LLVM release tarball is enough).
set -euo pipefail

DEVICE=$(cd "$(dirname "$0")/.." && pwd)
UNIXNU=${UNIXNU:-"$DEVICE/../unixnu"}
UEFI=${UEFI:-"$DEVICE/../uefi-pandora"}
UEfi_REF=${UEFI_REF:-f8cd5789f33614fabee0901fbb512b050efbaa58}
SEED=""
OS_NAME=${UNIXNU_OS:-ios-27.3-24C69}

while [ $# -gt 0 ]; do
  case "$1" in
    --seed) SEED="$2"; shift 2 ;;
    --uefi) UEFI="$2"; shift 2 ;;
    --unixnu) UNIXNU="$2"; shift 2 ;;
    --device) DEVICE="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

[ -n "$SEED" ] || { echo "--seed HEX is required; board.toml marks unique_chip_id required" >&2; exit 2; }
[ -d "$UNIXNU" ] || { echo "UniXNU checkout not found: $UNIXNU" >&2; exit 2; }

# The shared UEFI tree plus the overlay of this repository. A checkout that already has
# Platforms/Xiaomi/pandoraPkg is used as is.
if [ ! -f "$UEFI/Platforms/Xiaomi/pandoraPkg/pandora.dsc" ]; then
  if [ ! -d "$UEFI/.git" ]; then
    git init --quiet "$UEFI"
    git -C "$UEFI" remote add origin https://github.com/UniXNU/uefi-sheng.git
    git -C "$UEFI" fetch --quiet --depth 1 origin "$UEFI_REF"
    git -C "$UEFI" checkout --quiet FETCH_HEAD
  fi
  cp -R "$DEVICE/uefi-overlay/." "$UEFI/"
fi

cd "$UNIXNU"
./unixnu defconfig pandora_ipados27_defconfig --device "$DEVICE" --os "$OS_NAME"
./unixnu fetch --device "$DEVICE" --os "$OS_NAME"
./unixnu tree  --device "$DEVICE" --os "$OS_NAME"

./unixnu build firmware --device "$DEVICE" --os "$OS_NAME" --uefi "$UEFI"
# kernel and payload share one invocation; [payload.runtime] enabled = false keeps this a
# first-boot image without a Data seed.
./unixnu build kernel payload --device "$DEVICE" --os "$OS_NAME" --uefi "$UEFI" \
  --unique-chip-id "$SEED"
DTB="out/pandora/$OS_NAME/pandora_ipados27/device-tree/hardware.dtb"
./unixnu bootimg --device "$DEVICE" --os "$OS_NAME" --uefi "$UEFI" --dtb "$DTB"

IMAGE="out/pandora/$OS_NAME/pandora_ipados27/boot/boot.img"
[ -f "$IMAGE" ] || { echo "boot.img was not produced at $IMAGE" >&2; exit 1; }
ls -l "$IMAGE"
shasum -a 256 "$IMAGE"
