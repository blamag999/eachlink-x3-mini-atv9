# Eachlink X3 Mini — Hồ sơ & Cấu hình Tối ưu ROM ATV9

Bộ hồ sơ kỹ thuật, tệp cấu hình trích xuất từ ROM gốc, cấu hình tối ưu và tập lệnh tự động hóa tinh chỉnh **Android TV 9 (ATV9)** cho TV Box **Eachlink X3 Mini** (Amlogic S905X3, RAM 4GB DDR3, Wi-Fi RTL8821CS).

> **Lưu ý:** Repository này chỉ lưu trữ tệp cấu hình nguồn (text/DTS/env), hồ sơ thiết bị, tài liệu và script — **chưa build và không chứa file firmware `.img`**.

---

## 1. Thông tin nền đã xác minh

| Hạng mục | Chi tiết |
| --- | --- |
| **Thiết bị** | Eachlink X3 Mini |
| **Phần cứng** | Amlogic S905X3 (SM1) · RAM 4GB DDR3 · Wi-Fi RTL8821CS |
| **ROM nền** | `X3MINI_ATV9_4GB_RTL8821CS_TEST.img` |
| **Nguồn ROM nền** | `X3Mini Boxtruyenhinh 20201129` (DaivietPDA), nền OEM `yxt-rd01` (`22/05/2020`) |
| **Hệ điều hành** | Android 9 (API 28) · 32-bit `armeabi-v7a` · `userdebug` · Project Treble |
| **Link tải ROM nền** | [Google Drive — X3MINI_ATV9_4GB_RTL8821CS_TEST.rar](https://drive.google.com/file/d/1B8bGFM4O1OoUWFZeaRmRBrYXtsngOu6i/view) |
| **DTB chuẩn** | `sm1_ac213_4g` (`sd@ffe05000` đã bật `status = "okay"`, xem `extracted/sm1_ac213_4g.dts`) |
| **U-Boot (BL33)** | Đã xác minh mở sẵn multiboot SD (`autoscr`, `fatload`, `mmcinfo`, `saveenv`, `update`, `recovery_from_sdcard`, `aml_autoscript`, `upgrade_key=GPIOAO_3`, xem `extracted/uboot_env.txt`) — giống 100% U-Boot bản Stock `X3_Stock_9_20191214` |

> **Cảnh báo:** **KHÔNG** dùng `BL2` hay `DTB` của bản Stock `X3_Stock_9_20191214` vì khác cấu hình RAM DDR3 và thiếu DTB 4GB (`sm1_ac213_4g`).

---

## 2. Phương án tối ưu đã chốt

### 2.1. Debloat (`config/debloat.list`)
- **Phân vùng `system`:**
  - Gỡ `/system/app/{Chrome,Gallery2,Camera2,PrintSpooler,GooglePrintRecommendationService,BasicDreams,WAPPushManager,talkback,GoogleCalendarSyncAdapter,GoogleContactsSyncAdapter}`, `/system/priv-app/CalendarProvider`.
  - Gỡ launcher gốc (`TvLauncher`, `LeanbackLauncher`, `ATVLauncher`, `MboxLauncher`) để CleanYourTV v3.6 làm launcher mặc định.
  - Bổ sung theo `cleanyourtv` (an toàn trên Amlogic ATV9): đề xuất màn hình chính (`TVRecommendations`/`LeanbackRecommendations`), telemetry/bugreport (`GoogleFeedback`, `TvBugReportSender`, `TvFeedbackConsent`), `Backdrop` (Ambient screensaver), `Videos`/`Music2`/`PlayGames`, `LiveTv`, `PlayAutoInstallConfig`.
- **Phân vùng `vendor`:** gỡ `/etc/bootvideo`, `/etc/bootvideo.zip`.
- **Phân vùng `product`:** gỡ `/app/OTAUpgrade`, `/app/PlayAutoInstallConfig`.
- **Giữ nguyên:** `Tubesky` (Google Play Store TV), `Pumpkin` (Voice Search), `FileBrowser` (X-plore), `AppDrawer`, `DroidTvSettings`, `BluetoothRemote`, `RemoteIME`, `SubTitle`.
- **YouTube:** Không cài sẵn YouTube mod — người dùng tự cài YouTube chính chủ sau khi flash ROM.

### 2.2. Tối ưu thời gian khởi động (Boot time nhanh nhất)
Giữ nguyên logo **X3** tĩnh từ U-Boot cho tới khi vào thẳng giao diện ATV9:
- Xóa `/etc/bootvideo` và `/etc/bootvideo.zip` trong `vendor.PARTITION`
- Đặt `service.bootvideo=0` và xóa `persist.vendor.media.bootvideo` trong `vendor/build.prop`
- Thêm `debug.sf.nobootanimation=1` vào `system/build.prop`

### 2.3. Tinh chỉnh `build.prop`
- **`config/system_build.prop.patch` (`/system/build.prop`):**
  - `ro.build.display.id=X3Mini ATV9 Lite Optimized`
  - `debug.sf.nobootanimation=1`
  - `profiler.force_disable_err_rpt=1`, `profiler.force_disable_ulog=1`, `ro.config.nocheckin=1`
  - `wifi.supplicant_scan_interval=180`
- **`config/vendor_build.prop.patch` (`/build.prop` trong `vendor`):**
  - `ro.vendor.sw.version=X3Mini ATV9 Lite Optimized`
  - `service.bootvideo=0`, xóa `persist.vendor.media.bootvideo`
  - `config.disable_bluetooth=false` (bật Bluetooth hệ thống cho chip combo RTL8821CS để ghép nối remote Bluetooth)
  - `persist.bluetooth.btsnoopsize=0`
  - `service.adb.tcp.port=5555` (chạy `adb reboot update` để boot SD card không cần chọc tăm)
  - Tối ưu Dalvik VM heap cho 4GB RAM: `heapstartsize=16m`, `heapgrowthlimit=256m`, `heapsize=512m`, `heaptargetutilization=0.75`, `heapminfree=2m`, `heapmaxfree=8m`

### 2.4. Remote Bluetooth Xiaomi Mi Box S 4K 3rd Gen (`docs/BT_REMOTE_MIBOX_S3.md`)
- Bật Bluetooth trong `vendor/build.prop` (`config.disable_bluetooth=false`, giữ `persist.bluetooth.rtkcoex=true` và `BluetoothRemote`).
- Tích hợp sẵn keylayout trong `overlay/vendor/usr/keylayout/` (`XiaomiRC.kl`, `Vendor_2717_Product_32b9.kl`, `Vendor_2717_Product_32b1.kl`, `Vendor_2717_Product_32b0.kl`) — map đầy đủ phím nguồn (`WAKE`), D-Pad, Back, Home (fix bẫy `MOVE_HOME`), Volume, Voice/Assistant, Apps, Guide, TV Input.

### 2.5. Giao diện Launcher mặc định — CleanYourTV v3.6
- Nguồn: [blamag999/cleanyourtv (`custom/launcher-v3.6`)](https://github.com/blamag999/cleanyourtv/tree/custom/launcher-v3.6) (`com.gathin.tvhome`, `minSdk 26`, thuần Java, tương thích 100% ATV9 32-bit `armeabi-v7a`).
- Script `scripts/build_cleanyourtv.sh` tự động clone & build bản release gọn nhẹ (R8 minify).
- `scripts/optimize_rom.sh` gỡ launcher gốc trong `config/debloat.list` và cài `CleanYourTV.apk` vào `/system/priv-app/CleanYourTV/CleanYourTV.apk`, giúp Android TV 9 **tự động dùng CleanYourTV v3.6 làm launcher mặc định ngay lần khởi động đầu tiên**.

---

## 3. Cấu trúc thư mục

```text
.
├── README.md
├── .gitignore
├── config/
│   ├── device_profile.json      # Hồ sơ phần cứng, ROM nền, DTB, U-Boot, BT remote & launcher
│   ├── debloat.list             # Danh sách ứng dụng, bootvideo & launcher gốc gỡ bỏ
│   ├── system_build.prop.patch  # Patch cho /system/build.prop
│   └── vendor_build.prop.patch  # Patch cho /build.prop (vendor)
├── overlay/
│   └── vendor/usr/keylayout/    # Keylayout cho remote Bluetooth Mi Box S 4K 3rd Gen (XiaomiRC / Vendor_2717)
├── extracted/                   # Các tệp cấu hình nguồn trích xuất từ ROM nền
│   ├── system_build.prop
│   ├── vendor_build.prop
│   ├── product_build.prop
│   ├── uboot_env.txt            # Toàn bộ 68 biến default_environment giải nén từ BL33 LZ4C
│   ├── sm1_ac213_4g.dts         # Device Tree dịch ngược từ _aml_dtb.PARTITION
│   ├── remote.cfg
│   ├── remote.tab1
│   ├── remote.tab2
│   ├── remote.tab3
│   ├── fstab.amlogic
│   ├── platform.conf
│   └── aml_sdc_burn.ini
├── docs/
│   ├── SD_BOOT_GUIDE.md         # Hướng dẫn boot hệ điều hành từ thẻ nhớ SD
│   └── BT_REMOTE_MIBOX_S3.md    # Hướng dẫn ghép nối & kiểm tra remote BT Mi Box S 4K 3rd Gen
└── scripts/
    ├── build_cleanyourtv.sh     # Tải & build CleanYourTV v3.6 APK (custom/launcher-v3.6)
    ├── optimize_rom.sh          # Unpack -> debloat -> cài CleanYourTV & .kl -> patch -> pack --verify
    ├── inspect_fip.py           # Kiểm tra FIP / U-Boot (BL33 LZ4C) & xuất default_environment
    └── extract_dtb.py           # Trích xuất DTB, kiểm tra sm1_ac213_4g và sd@ffe05000
```

---

## 4. Hướng dẫn sử dụng nhanh

### 4.1. Kiểm tra cấu hình tối ưu (`--dry-run`) hoặc build ROM
```bash
# Kiểm tra danh sách debloat, patch, keylayout & launcher (không build .img)
./scripts/optimize_rom.sh --dry-run

# Build ROM .img tối ưu kèm CleanYourTV v3.6 mặc định & keylayout Mi Box S 4K 3rd Gen
./scripts/optimize_rom.sh \
  --build-launcher \
  -i /path/to/X3MINI_ATV9_4GB_RTL8821CS_TEST.img \
  -o /path/to/X3MINI_ATV9_Lite_Optimized.img
```

### 4.2. Kiểm tra U-Boot (BL33) và DTB
```bash
# Xác minh U-Boot BL33 LZ4C và xuất default_environment
python3 scripts/inspect_fip.py path/to/bootloader.PARTITION --export-env extracted/uboot_env.txt

# Trích xuất & dịch ngược DTB sm1_ac213_4g
python3 scripts/extract_dtb.py path/to/_aml_dtb.PARTITION --filter sm1_ac213_4g --decompile -o work/dtb
```

Xem chi tiết cách boot CoreELEC / Armbian / EmuELEC từ thẻ nhớ tại [docs/SD_BOOT_GUIDE.md](docs/SD_BOOT_GUIDE.md) và hướng dẫn ghép nối remote Bluetooth Mi Box S 4K 3rd Gen tại [docs/BT_REMOTE_MIBOX_S3.md](docs/BT_REMOTE_MIBOX_S3.md).
