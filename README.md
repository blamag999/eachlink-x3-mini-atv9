# Eachlink X3 Mini — Hồ sơ & Cấu hình Tối ưu ROM ATV9

Bộ hồ sơ kỹ thuật, cấu hình tối ưu và tập lệnh hỗ trợ tinh chỉnh **Android TV 9 (ATV9)** cho TV Box **Eachlink X3 Mini** (Amlogic S905X3, RAM 4GB DDR3, Wi-Fi RTL8821CS).

> **Lưu ý:** Repository này chỉ lưu trữ hồ sơ thiết bị, cấu hình tối ưu, tài liệu và script xử lý — **chưa build và không chứa file firmware `.img`**.

---

## 1. Thông tin nền đã xác minh

| Hạng mục | Chi tiết |
| --- | --- |
| **Thiết bị** | Eachlink X3 Mini |
| **Phần cứng** | Amlogic S905X3 (SM1) · RAM 4GB DDR3 · Wi-Fi RTL8821CS |
| **ROM nền** | `X3MINI_ATV9_4GB_RTL8821CS_TEST.img` |
| **Nguồn ROM nền** | Boxtruyenhinh / DaivietPDA (`20201129`), nền OEM `yxt-rd01` (`20200522`) |
| **Hệ điều hành** | Android 9 (API 28) · 32-bit `armeabi-v7a` · `userdebug` · Project Treble |
| **Link tải ROM nền** | [Google Drive — X3MINI_ATV9_4GB_RTL8821CS_TEST.img](https://drive.google.com/file/d/1B8bGFM4O1OoUWFZeaRmRBrYXtsngOu6i/view) |
| **DTB chuẩn** | `sm1_ac213_4g` (`sd@ffe05000` đã bật `status="okay"`) |
| **U-Boot (BL33)** | Đã xác minh mở sẵn multiboot SD: `autoscr`, `fatload`, `mmcinfo`, `saveenv`, `update`, `recovery_from_sdcard`, `aml_autoscript`, `upgrade_key=GPIOAO_3` — giống 100% bản Stock `X3_Stock_9_20191214` |

> **Cảnh báo:** **Không** dùng `BL2` hay `DTB` của bản Stock `X3_Stock_9_20191214` vì khác cấu hình RAM DDR3 và thiếu DTB 4GB (`sm1_ac213_4g`).

---

## 2. Phương án tối ưu đã chốt

### 2.1. Debloat (`config/debloat.list`)
- **Gỡ bỏ:**
  - `/system/app/`: `Chrome`, `Gallery2`, `Camera2`, `PrintSpooler`, `GooglePrintRecommendationService`, `BasicDreams`, `WAPPushManager`, `talkback`, `GoogleCalendarSyncAdapter`, `GoogleContactsSyncAdapter`
  - `/system/priv-app/`: `CalendarProvider`
  - `/product/app/`: `OTAUpgrade`
- **Giữ lại:**
  - `Tubesky` (Play Store TV)
  - `Pumpkin` (Voice)
  - `FileBrowser` (X-plore)
  - `AppDrawer`
- **YouTube:** Không cài sẵn YouTube mod — người dùng tự cài YouTube chính chủ sau khi flash ROM.

### 2.2. Tối ưu thời gian khởi động (Boot time nhanh nhất)
Giữ nguyên logo **X3** tĩnh từ U-Boot cho tới khi vào thẳng giao diện ATV9:
- Xóa `/vendor/etc/bootvideo` và `/vendor/etc/bootvideo.zip`
- Đặt `service.bootvideo=0`
- Xóa thuộc tính `persist.vendor.media.bootvideo`
- Thêm `debug.sf.nobootanimation=1` vào `/system/build.prop`

### 2.3. Tinh chỉnh `build.prop` (`config/system_build_prop.conf`, `config/vendor_build_prop.conf`)
- Tên hiển thị ROM: `ro.build.display.id=X3Mini ATV9 Lite Optimized`
- Tắt Bluetooth HCI snoop log: `persist.bluetooth.btsnoopsize=0`
- Tắt log / error report / checkin nền:
  - `profiler.force_disable_err_rpt=1`
  - `profiler.force_disable_ulog=1`
  - `ro.config.nocheckin=1`
- Giãn khoảng thời gian quét Wi-Fi nền: `wifi.supplicant_scan_interval=180`
- Giữ ADB qua TCP: `service.adb.tcp.port=5555` (phục vụ lệnh `adb reboot update` để boot SD card)
- Tối ưu Dalvik VM heap cho 4GB RAM:
  - `dalvik.vm.heapstartsize=16m`
  - `dalvik.vm.heapgrowthlimit=256m`
  - `dalvik.vm.heapsize=512m`
  - `dalvik.vm.heapminfree=2m`

---

## 3. Cấu trúc thư mục

```text
.
├── README.md
├── .gitignore
├── config/
│   ├── device_profile.json      # Hồ sơ phần cứng, ROM nền, DTB, U-Boot đã xác minh
│   ├── debloat.list             # Danh sách ứng dụng gỡ bỏ
│   ├── system_build_prop.conf   # Quy tắc tinh chỉnh /system/build.prop
│   └── vendor_build_prop.conf   # Quy tắc tinh chỉnh /vendor/build.prop
├── docs/
│   └── SD_BOOT_GUIDE.md         # Hướng dẫn boot hệ điều hành từ thẻ nhớ SD
└── scripts/
    ├── optimize_rom.sh          # Script áp dụng debloat, fast boot và build.prop lên phân vùng đã unpack/mount
    ├── inspect_fip.py           # Kiểm tra FIP / U-Boot (BL33) và xác minh multiboot SD
    └── extract_dtb.py           # Trích xuất DTB, kiểm tra sm1_ac213_4g và sd@ffe05000
```

---

## 4. Hướng dẫn sử dụng nhanh

### 4.1. Kiểm tra trước khi áp dụng tối ưu (`--dry-run`)
Sau khi unpack/mount các phân vùng `system`, `vendor`, `product` từ `X3MINI_ATV9_4GB_RTL8821CS_TEST.img`:

```bash
# Chạy thử (không sửa đổi file thật)
./scripts/optimize_rom.sh --root /path/to/unpacked_partitions --dry-run

# Áp dụng thật
./scripts/optimize_rom.sh --root /path/to/unpacked_partitions
```

Hoặc chỉ định từng phân vùng riêng lẻ:

```bash
./scripts/optimize_rom.sh \
  --system /mnt/system \
  --vendor /mnt/vendor \
  --product /mnt/product
```

### 4.2. Kiểm tra U-Boot (BL33) và DTB
```bash
# Xác minh U-Boot hỗ trợ multiboot SD
python3 scripts/inspect_fip.py path/to/bootloader.PARTITION

# Trích xuất & kiểm tra DTB sm1_ac213_4g
python3 scripts/extract_dtb.py path/to/_aml_dtb.PARTITION --filter sm1_ac213_4g --decompile -o work/dtb
```

Xem chi tiết cách boot CoreELEC / Armbian / EmuELEC từ thẻ nhớ tại [docs/SD_BOOT_GUIDE.md](docs/SD_BOOT_GUIDE.md).
