# TB710FU Board Layer (L1 Minimal Display + Input Boundary)

This directory documents the L1 board-specific contract for Lenovo TB710FU (`SM8650Q-AB`, `macos-27.3-26C5035r`).

## Active L1 Board Components

- **Board manifest & defconfig**: `board.toml`, `configs/tb710fu_macos_defconfig`, `soc/`
- **UEFI GOP Display**: `package/GopDisplayLayout.h`, `package/GopDisplayStart.cpp`, `package/GopDisplaySupport.cpp`, `scripts/build-tb710fu-gop-display.py`, `scripts/check-gop-display-layout.py`
- **Touch / HID Input**: `package/Tb710fuInput/`, `scripts/build-tb710fu-input.py`, `scripts/check-tb710fu-input-host.py`
- **Source Storage (UFS)**: `package/SourceStorage.cpp`, `package/SourceRoot*.cpp`, `package/Tb710fuSourceStorage/`, `patches/ufs/` (7 probe-free patches)
- **USB CDC Control & Panic Drain**: `package/Tb710fuUsbCdc/` (with `settle_ms=60000`, zero LiveLog/GPU dependencies)
- **macOS 27 Services & Watchdog Policy**: `package/Macos27Services.cpp`, `package/AppleKeyStoreHooks.cpp`, `package/BootWatchdogPolicy.c`

## Excluded from L1

- All diagnostic probes (`Tb710fuLiveLog`, `ramoops`, `*-checkpoints`, `Tb710fuUfsProbe`)
- All legacy GPU stacks (`Tb710fuGpu`, `patches/adreno-metal/`, `metal2vulkan`, `turnip`)
- Unrelated peripherals deferred past Gate 1 (`audio`, `bluetooth`, `wifi`, `adsp`, `power`, `platform`)
