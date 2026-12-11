# Verified Runtime Addon & TrustCache (`assets/verified/`)

Hardware-verified on **Lenovo Xiaoxin Pad Pro GT (`TB710FU`, SM8650Q-AB)** running **macOS 27.3 (`26C5035r`, arm64e)** with kernel `v61` (`47271591537` / `807f408`).

## Files

- `v55-nativemetal-touch-wifi-bt.gpuaddon` (`28,995,528` B, `NGPUADD2`, 21 entries, SHA-256 `6e20591999e1642b65b32dadacdfb9628a3fc1e4d45808d3bb46d9c7c35d2b04`)
  - **Adreno 750 L3 `NativeMetal`**: `AGXMetalA750.bundle` (`NativeMetal@60f4f9f`, zero Vulkan / zero Turnip)
  - **APFS Boot Helper**: `apfs_boot_util`
  - **ADSP PAS/GLINK**: `EFI/UniXNU/firmware/Adsp/adsp.mbn`, `adsp_dtb.mbn`
  - **Touchscreen (Novatek NT36532)**: `EFI/UniXNU/firmware/Touch/novatek_nt36532_fw.bin`
  - **Wi-Fi 7 (Qualcomm WCN7850 hw2.0)**: `EFI/UniXNU/firmware/Wifi/amss.bin`, `m3.bin`, `board-2.bin`, `board.bin`
  - **Bluetooth (Qualcomm WCN7850 Hamilton)**: `EFI/UniXNU/firmware/Adsp/hmtbtfw20.tlv`, `hmtnv20.bin`
  - **Wi-Fi Userspace**: `bin/unixnu-wpa_supplicant` (arm64e ad-hoc signed, CDHash `0c1468ea790ff443aadb9676d051e1ce855c0ed7`), `etc/wifi/wpa_supplicant.conf`, `Library/LaunchDaemons/org.unixnu.wifi.supplicant.plist`
- `v55-nativemetal-touch-wifi.trustcache` (`451,420` B, 6 modules, SHA-256 `da96cb590f3044ef2e56b8017d20e8758b7d59e012666ebe89401a5bb00f4a2c`)
  - Covers `AGXMetalA750`, `apfs_boot_util`, and `unixnu-wpa_supplicant`.

> Contains no Apple IPSW binaries, no signing keys, no `.env` files, and no personal credentials.
