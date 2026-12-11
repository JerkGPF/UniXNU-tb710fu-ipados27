# TB710FU peripheral evidence from progt

The results below add board measurements and host test cases to the TB710FU inventory. The 2026-12-02 comparison used `main@976c191` and `dev@43f6450`. PL93 was an independent macOS 27.3 (`26C5035r`) build series based on device commit `9308774`. Use the candidate and OS named for each result. The native port tracks its own hardware milestones in [STATUS.md](../STATUS.md).

## macOS observations on the PL93 tablet

| Subsystem | Observed on PL93 | Next hardware check on this port |
| --- | --- | --- |
| WCN7850 Wi-Fi | Nov 29 candidates reached PCIe register and firmware reads. A Nov 30 candidate crashed during DMA-device registration. A later boot progressed past that point, with dedicated DMA mapping still pending. | Record the PCIe link, working DMA, network scan, association and bidirectional traffic separately. [PL93 timeline][pl93] |
| WCN7850 Bluetooth | An earlier scan received BLE advertisements. On Nov 30 one candidate stopped during controller firmware initialization. | Repeat initialization, pair a peripheral in Settings and reconnect after a power cycle. [PL93 hardware record][hw] |
| Touch and wake | Single-finger tap and drag worked on one candidate. A short power press locked the screen. One 60-second standby trial restored desktop output. Other runs left the backlight lit or failed to wake with the power key. | Record physical backlight off, wake source, USB state and the first touch after wake in the same run. [PL93 hardware record][hw] |

## Tests reproducible on a development Mac

In the progt macOS checkout at `8e7242c`, run `make test`. The inputs are synthetic frames, protocol replies, H4 byte streams and interrupt IDs. [Test targets][make]

| Component | What the test exercises |
| --- | --- |
| Rear-camera frame conversion | A 4208 × 3120 MIPI RGGB10 frame with a 5376-byte input stride produces a 2104 × 1560 BGRA Core Media sample. A small color fixture checks Bayer positions and row padding. Live sensor capture and preview under XNU remain open. [Core Media test][raw] |
| USB-C connector | The PL93 integration uses the [UniXNU QcomDwc3 UCSI client][qcom] on the PMIC GLINK channel. Simulated v1/v2 replies cover a stale read during a write, busy polling, an undersized status and a connector-change acknowledgement. Actual host-mode enumeration still needs a downstream peripheral. [PL93 integration patch][ucsi-patch] · [UCSI test][ucsi] |
| Bluetooth UART | 92 checks exercise H4 packet boundaries, in-band sleep/wake bytes inside packet payloads, bounded wake retries and short writes. These tests run against an in-memory serial peer. [Serial test][h4] |
| GICv3 LPI | The existing `dev` build already emits the LPI dispatcher. The progt test also passed against that emitted header at `43f6450`. It checks the classification of all 24-bit interrupt IDs and races two handlers for a single registration. Device MSI delivery needs a separate hardware trace. [Build script](../scripts/build-tb710fu-armcpu.py) · [LPI test][lpi] |

The station reconnect patch addresses a later Wi-Fi stage. It tracks whether firmware has already started the station vdev across channel-context changes. Progt verified patch applicability against Linux stable v7.0.14. It has no macOS association or PCIe link-training result. [Patch and attribution][vdev] · [Source baseline][sources]

## Camera and audio on Ubuntu hardware

The Ubuntu sections summarize progt's measurements on a TB710FU. The camera IDs, detailed display trials, PON sequence and Nov 15 network timings below come from the contributor's bench notes. Links identify publicly available code and follow-up tests for the same subsystems.

| Sensor | Board evidence | Capture result |
| --- | --- | --- |
| Rear OV13B10 | Chip ID `0x560d42` at CCI0 master 1, address `0x36`, with a 24 MHz sensor clock and four lanes on CSI PHY4. The candidate GT9772B focus actuator at CCI1 address `0x0c` responded and a lens adjustment changed the observed focus. | 4208 × 3120 RAW on Linux. A later reboot with the front camera enabled yielded three more rear RAW frames. [Public autofocus test][focus] · [Post-reboot rear capture][torch] |
| Front GC13A2 | The Nov 17 investigation read ID `0x13a2` at CCI0 master 0, address `0x39`, using MCLK1 at 19.2 MHz and four RAW10 lanes on PHY1. | Three 4208 × 3120 RAW frames. After reboot the software ISP produced 60 frames at 1280 × 720, about 30 fps. Red/blue Bayer order and color calibration remain open. [Follow-up front-camera capture][torch] |
| Rear macro GC02M1 | Chip ID `0x02e0` at CCI1 master 0, address `0x37`. The overlay specifies a 24 MHz MCLK3 and one lane to CAMSS port 3. | Linux received eight 1600 × 1200 RAW10 frames at about 30 fps. [Sensor and RAW results][focus] · [Macro wiring][macro] |

On Nov 26, DroidLoom 49 on Ubuntu kernel `7.2.6-tb710fu-20261124` received five consecutive 640 × 480 Camera2 YUV frames from **each** camera. AudioRecord also captured four seconds of 48 kHz mono audio and detected a 1 kHz reference tone. [Camera2 and AudioRecord test][droid]

The rear torch uses PM8550 LED sources 1 and 4 in the Linux binding. An off/on/off test measured mean rear-camera brightness of 71.7, 166.1 and 97.2. This verifies optical output in torch mode. Exposure-synchronized flash remains open. [Torch configuration and optical test][torch]

For the microphone, the Ubuntu test identified two acoustic routes through the WCD9395 and the SoundWire host port needed for capture. The tester also heard all four speakers individually. The audio notes give the route, the silent control and the reference tone. [Capture topology and speaker test](AUDIO_AW88461_ADSP.md#capture-topology)

## Display, input and power on Ubuntu hardware

| Area | Result and test conditions |
| --- | --- |
| NT36532 panel | Switching the 120 Hz control to four mixers reproduced full-screen corruption. Four 800-pixel mixers and four DSC encoders produced a clean 144 Hz trial when each DSC pair used picture width **1600** and the panel/DSI PPS retained **3200**. The tester observed clean output for 20 s and 60 s. Later GNOME listed 60/120/144 Hz. Guarded trials held 144 → 60 and 120 → 60 before restoring 144 Hz. Physical scan rate was unmeasured and the mode gate excluded 90 Hz. [DSC pair-width implementation][dsc] · [First-login display check][display-test] |
| USB-C DisplayPort | With a Lenovo Y27q-30 the tester used the internal 3200 × 2000 display at 60 Hz and the external 2560 × 1440 display at about 165 Hz. During an earlier failure the compositor captured a complete internal frame while the physical LCD stayed gray. In another trial, internal 144 Hz plus external 59.951 Hz returned an atomic-commit error. A published hotplug test restored internal 120 Hz plus external 2560 × 1440 at 59.951 Hz. [Hotplug test][dp] · [External desktop input test][external] |
| USB-C data role | With a computer attached, a five-second Ubuntu UCSI observation showed a partner present, the tablet in device role and zero downstream devices. The target USB-C SSD was unavailable for a host-mode test. [Connector readback][usb-role] |
| Touch after panel reset | The old driver could wait for its five-second health poll to notice lost firmware. Reloading and verifying touch firmware after panel preparation and before enabling IRQ restored input in about 240–260 ms. A later revision reapplied charger-noise mode after reload even with USB still online. Four restores succeeded with power connected. Cable insertion/removal needs a separate test. [Panel and charger code][panel] · [Reboot validation][display-test] |
| Rotation and pen | The SSC accelerometer through FastRPC used the board mount matrix `0,1,0;-1,0,0;0,0,1`. The tester observed display and touch rotating together between portrait and landscape. In a separate DroidLoom 49 test the OEM pen produced tip and pressure events distinguishable from finger input. Native HID pen reports and all-orientation corner accuracy remain open. [Ubuntu rotation support][rotation] · [Pen test][pen] |
| Pogo keyboard and suspend | The keyboard uses GENI UART at `0xa9c000`, GPIO81 for plug detection, GPIO100 for TX enable and GPIO137 for wake. With the keyboard detached, a latched wake edge could cancel suspend. Suppressing only the detached keyboard's wake source yielded **5/5** RTC wakes from s2idle, with USB connected on kernel `7.2.6-tb710fu-20261124`. Attached-key wake and overnight drain remain unmeasured. [GENI UART][pogo] · [GPIO assignments][pogo-gpio] · [RTC wake test][sleep] |
| Folio cover | GPIO66 went low on close and high on open. GPIO81 stayed unchanged during the same test. Three physical close/open cycles locked and blanked the display, then restored it on opening. [Cover GPIO and wake policy][hall] |
| Charger cold start | After shutdown and insertion of a charger, the PMK8550 PON FIFO in SDAMs `0x7400`/`0x7500` recorded OFF, USB_CHARGER (`0x71c2`) and a new cold power-on sequence. This Nov 18 bench observation covers the boot reason. The Ubuntu charger-only UI remained a candidate. [Published test scope][display-test] |

## Wireless traffic on Ubuntu hardware

In the Nov 15 progt test on one 5 GHz HT40 connection, normal PCIe/DP interrupt counts increased while legacy poll ticks stayed at zero. Over 723 seconds all 300 simultaneous-load HTTP transfers completed. Wi-Fi off/on and a supplicant restart reconnected in 24.1 s and 23.1 s respectively, each followed by a successful download. A later, separate Wi-Fi 6 short test on one network reached 354 Mbit/s downstream. These provide same-board reference points for a future native traffic test. [Published Wi-Fi 6 and transfer results][speed]

A Bluetooth keyboard also generated real key events under Ubuntu. The tester disconnected it and confirmed the on-screen keyboard returned.

[pl93]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/docs/PROGRESS.md
[hw]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/docs/HARDWARE.md
[make]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/Makefile
[raw]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/tests/rear_camera_test.c
[qcom]: https://github.com/UniXNU/QcomDwc3/tree/e4efe95c903a737e0f5955e5b50a8fb4d2a7d718
[ucsi-patch]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/patches/usb-c/0001-export-ucsi-connector-status.patch
[ucsi]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/tests/ucsi_test.cpp
[h4]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/tests/bluetooth_serial_test.c
[lpi]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/tests/armcpu_lpi_test.cpp
[vdev]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/patches/ath12k-wifi/station-reconnect.patch
[sources]: https://github.com/fakerUZI/tb710fu-macos/blob/8e7242c5eaa286140936ba97796f69f1c76df80e/docs/SOURCES.md
[focus]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/kernel-offline-upgrade/attachments/flash-camera/CAMERA-QUALITY.md
[torch]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/kernel-offline-upgrade/attachments/flash-camera/README.md
[macro]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/kernel-offline-upgrade/attachments/flash-camera/tb-macro-raw.dtso
[droid]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/droidloom-camera-mic/attachments/README.md
[dsc]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/kernel-offline-upgrade/attachments/0002-tb710fu-display-touch-20261118.patch#L230-L242
[panel]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/kernel-offline-upgrade/attachments/0002-tb710fu-display-touch-20261118.patch#L618-L639
[display-test]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/kernel-offline-upgrade/attachments/VALIDATION.md
[dp]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/dp-refresh-profiles/attachments/README.md
[external]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/external-desktop-input/attachments/README.md
[usb-role]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/usb-c-ucsi-host-candidate/attachments/VALIDATION.md
[rotation]: https://github.com/fakerUZI/tb710fu-ubuntu-installer/blob/c556d96d5144081f16c9de8ede0b44d11963b5da/README.md
[pen]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/droidloom-native-pen/attachments/README.md
[pogo]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/pogo-keyboard-trial/attachments/pogo-uart-only.dts
[pogo-gpio]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/pogo-keyboard-trial/source/lenovo_keyboard_core.c#L1680-L1684
[sleep]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/pogo-suspend-wake/attachments/README.md
[hall]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/7eacd21047cbfa8939d87318ec31063fd495011e/contributions/cover-open-wake/attachments/README.md
[speed]: https://github.com/fakerUZI/tb710fu-repair-catalog/blob/0ba332e422262ef0103c96580dbedf2fca488f23/contributions/wifi-link-speed/attachments/README.md
