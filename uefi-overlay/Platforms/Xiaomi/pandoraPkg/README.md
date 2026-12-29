# pandoraPkg

UEFI package for the Xiaomi 17 Pro (pandora, SM8850).

This package is delivered as an overlay: CI checks out the shared UEFI tree, copies
`uefi-overlay/` from this device repository over it, and builds the `pandora` platform
from there. The token that drives this repository cannot create a standalone fork of
the UEFI tree, and an overlay keeps the device package next to the board facts it
depends on.

## What is here

`pandora.dsc` builds only modules whose sources are in repositories this device
already depends on. No hardware constant from another board is copied: the memory map,
the SPMI key registers, the UEFI FD base and size and the display plumbing all have to
be described from pandora's own device tree and documentation before their drivers are
added here.

## What is missing

The firmware stage is blocked, and this package cannot build yet.

`pandora.dsc` has to name a Qualcomm platform include, the way the reference port
includes `KailuaPkg/KailuaPkg.dsc.inc` for SM8550. The UEFI tree this device resolves
carries `Silicon/Qualcomm/KailuaPkg` and `Platforms/Qualcomm/qrd8550Pkg` only, and
pandora is SM8850 (`qcom,canoe`), so no platform package matches the SoC. Every UEFI
package in that tree targets SM8550 or older.

The reference port's package also carries a boot memory map library, a boot guard
driver, an SPMI key input driver and display logging. Each encodes board-specific
addresses, so none of them are copied here.

What pandora needs first:

1. An SM8850 platform package in the UEFI tree, with its PCDs for the memory map,
   UART and the UEFI FD base and size.
2. The memory map and FD placement taken from `dts/pandora.dts` and the SM8850
   documentation, not from another board.
3. Only then the drivers: key input, display hand-off and the Darwin boot loader.
