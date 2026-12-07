# Eachlink X3 Mini (S905X3) — ATV9 Optimization

Config, extracted firmware specs, and build scripts for **Eachlink X3 Mini** (S905X3 SM1, 4GB DDR3, RTL8821CS). No `.img` binaries stored in Git.

## Verified Base Specs
| Item | Details |
| :--- | :--- |
| **Base ROM** | `X3MINI_ATV9_4GB_RTL8821CS_TEST.img` ([GDrive](https://drive.google.com/file/d/1B8bGFM4O1OoUWFZeaRmRBrYXtsngOu6i/view)) — DaivietPDA `20201129`, OEM `yxt-rd01` |
| **OS / ABI** | Android 9 (API 28), `armeabi-v7a`, `userdebug`, Project Treble |
| **DTB** | `sm1_ac213_4g` (`sd@ffe05000` = `okay`, see `extracted/sm1_ac213_4g.dts`) |
| **U-Boot (BL33)** | Multiboot SD enabled (`autoscr`, `fatload`, `mmcinfo`, `saveenv`, `aml_autoscript`, `upgrade_key=GPIOAO_3`), identical to `X3_Stock_9_20191214` |

> **Warning:** Never use `BL2` or `DTB` from `X3_Stock_9_20191214` (incompatible DDR3 RAM init & missing `sm1_ac213_4g`).

## Optimizations
- **Debloat (`config/debloat.list`):**
  - `system`: Remove stock launchers (`TvLauncher`, `LeanbackLauncher`, `ATVLauncher`, `MboxLauncher`), `Chrome`, `Gallery2`, `Camera2`, `PrintSpooler`, `GooglePrintRecommendationService`, `BasicDreams`, `WAPPushManager`, `talkback`, `GoogleCalendarSyncAdapter`, `GoogleContactsSyncAdapter`, `CalendarProvider`, `TVRecommendations`/`LeanbackRecommendations`, `GoogleFeedback`, `TvBugReportSender`, `TvFeedbackConsent`, `Backdrop`, `Videos`, `Music2`, `PlayGames`, `LiveTv`, `PlayAutoInstallConfig`.
  - `vendor` / `product`: Remove `/etc/bootvideo*`, `OTAUpgrade`, `PlayAutoInstallConfig`.
  - Keep: `Tubesky`, `Pumpkin`, `FileBrowser`, `AppDrawer`, `DroidTvSettings`, `BluetoothRemote`, `RemoteIME`, `SubTitle`. (No prebundled YouTube mod.)
- **Fast Boot:** Delete `/etc/bootvideo*`, set `service.bootvideo=0` (vendor) & `debug.sf.nobootanimation=1` (system).
- **`build.prop` (`config/*.patch`):**
  - `system`: `ro.build.display.id=X3Mini ATV9 Lite Optimized`, `debug.sf.nobootanimation=1`, `profiler.force_disable_err_rpt=1`, `profiler.force_disable_ulog=1`, `ro.config.nocheckin=1`, `wifi.supplicant_scan_interval=180`.
  - `vendor`: `ro.vendor.sw.version=X3Mini ATV9 Lite Optimized`, `config.disable_bluetooth=false`, `persist.bluetooth.btsnoopsize=0`, `service.adb.tcp.port=5555`, 4GB Dalvik (`heapstartsize=16m`, `heapgrowthlimit=256m`, `heapsize=512m`, `heaptargetutilization=0.75`, `heapminfree=2m`, `heapmaxfree=8m`).
- **Launcher:** CleanYourTV v3.6 (`com.gathin.tvhome`, [custom/launcher-v3.6](https://github.com/blamag999/cleanyourtv/tree/custom/launcher-v3.6)) -> `/system/priv-app/CleanYourTV/CleanYourTV.apk`.
- **BT Remote:** Xiaomi Mi Box S 4K 3rd Gen `.kl` in `overlay/vendor/usr/keylayout/` (`XiaomiRC.kl`, `Vendor_2717_Product_32b0/32b1/32b9.kl`).

## Structure & Usage
- `AGENTS.md`, `config/`, `docs/` ([SD_BOOT_GUIDE.md](docs/SD_BOOT_GUIDE.md), [BT_REMOTE_MIBOX_S3.md](docs/BT_REMOTE_MIBOX_S3.md)), `extracted/`, `overlay/`, `scripts/`.
```bash
./scripts/optimize_rom.sh --dry-run
./scripts/optimize_rom.sh --build-launcher -i base.img -o X3MINI_ATV9_Lite_Optimized.img
python3 scripts/inspect_fip.py bootloader.PARTITION --export-env extracted/uboot_env.txt
python3 scripts/extract_dtb.py _aml_dtb.PARTITION --filter sm1_ac213_4g --decompile -o work/dtb
```
