# Hướng dẫn Boot hệ điều hành từ thẻ nhớ SD (Multiboot) trên Eachlink X3 Mini

Tài liệu này hướng dẫn kích hoạt và sử dụng tính năng boot từ thẻ nhớ microSD (CoreELEC, EmuELEC, Armbian, Batocera...) trên **Eachlink X3 Mini (Amlogic S905X3, RAM 4GB DDR3, Wi-Fi RTL8821CS)** chạy ROM nền **ATV9 (`X3MINI_ATV9_4GB_RTL8821CS_TEST.img`)**.

---

## 1. Xác minh phần cứng & Bootloader

| Thành phần | Trạng thái đã xác minh |
| --- | --- |
| **DTB Android chuẩn** | `sm1_ac213_4g` — node `sd@ffe05000` đã bật `status = "okay"` |
| **U-Boot (BL33)** | Mở sẵn multiboot SD (giống 100% bản Stock `X3_Stock_9_20191214`) |
| **Lệnh / biến U-Boot đã kiểm chứng** | `autoscr`, `fatload`, `mmcinfo`, `saveenv`, `update`, `recovery_from_sdcard`, `aml_autoscript` |
| **Nút Reset phần cứng** | `upgrade_key = GPIOAO_3` (nằm trong lỗ AV) |
| **ADB qua mạng (TCP)** | Mở sẵn cổng `5555` (`service.adb.tcp.port=5555`) |

> **Cảnh báo quan trọng:**
> **KHÔNG** thay thế `BL2` hoặc `DTB` từ bản Stock `X3_Stock_9_20191214` vào bản ATV9 này.
> Bản Stock dùng cấu hình RAM DDR3 khác và thiếu DTB 4GB (`sm1_ac213_4g`), dễ gây treo boot hoặc sai dung lượng RAM. U-Boot (BL33) trong `X3MINI_ATV9_4GB_RTL8821CS_TEST.img` đã có sẵn đầy đủ tính năng multiboot SD.

---

## 2. Chuẩn bị thẻ nhớ SD

1. Tải bản image hệ điều hành hỗ trợ **Amlogic S905X3 (SM1)** (ví dụ: CoreELEC-Amlogic-ng, EmuELEC, Armbian).
2. Ghi image ra thẻ nhớ microSD bằng **Rufus**, **BalenaEtcher** hoặc `dd`.
3. Mở phân vùng `FAT32` (phân vùng boot đầu tiên) trên thẻ nhớ:
   - Chọn file DTB phù hợp cho **S905X3 4GB** (ví dụ trên CoreELEC: `device_trees/sm1_s905x3_4g.dtb` hoặc `sm1_s905x3_4g_1gbit.dtb` tùy cấu hình LAN thực tế) và copy ra thư mục gốc đổi tên thành `dtb.img`.
   - Đảm bảo có sẵn file `aml_autoscript` (thường đã đi kèm sẵn trong image CoreELEC/EmuELEC/Armbian).

---

## 3. Hai cách kích hoạt Boot SD lần đầu

Chỉ cần kích hoạt **1 lần duy nhất** để U-Boot chạy `aml_autoscript` và lưu biến môi trường (`saveenv`). Các lần sau, chỉ cần cắm thẻ SD là máy tự boot vào hệ điều hành trên thẻ; rút thẻ SD ra máy sẽ tự boot vào ATV9 trong eMMC.

### Cách 1: Dùng ADB qua mạng (Khuyên dùng — không cần chọc nút Reset)

Bản cấu hình tối ưu giữ sẵn `service.adb.tcp.port=5555`, nên bạn có thể kích hoạt ngay qua LAN/Wi-Fi:

1. Cắm thẻ nhớ SD đã chuẩn bị vào khe thẻ của Eachlink X3 Mini khi máy đang chạy ATV9.
2. Xem địa chỉ IP của Box trong **Cài đặt → Mạng** (ví dụ `192.168.1.50`).
3. Trên máy tính (Windows/Linux/macOS đã cài `adb`), chạy:

```bash
adb connect 192.168.1.50:5555
adb reboot update
```

4. Box sẽ tự khởi động lại, U-Boot thực thi `recovery_from_sdcard` / `aml_autoscript`, lưu biến môi trường và boot thẳng vào hệ điều hành trên thẻ SD.

### Cách 2: Dùng nút Reset phần cứng (phương pháp tăm / `GPIOAO_3`)

Dùng khi không kết nối được ADB hoặc máy không vào được Android:

1. Rút nguồn điện của Eachlink X3 Mini.
2. Cắm thẻ nhớ SD đã chuẩn bị vào máy.
3. Dùng que tăm nhấn và **giữ** nút Reset bên trong lỗ AV (`upgrade_key=GPIOAO_3`).
4. Vừa giữ nút Reset vừa cắm dây nguồn.
5. Giữ khoảng 5–8 giây cho tới khi thấy màn hình chuyển sang logo của hệ điều hành trên thẻ SD (hoặc màn hình chớp khởi động lại lần 2) thì thả tay.

---

## 4. Kiểm tra lại Bootloader & DTB bằng script trong repo

Nếu bạn muốn tự kiểm chứng lại file phân vùng trích xuất từ ROM gốc:

```bash
# Kiểm tra U-Boot (BL33) và các lệnh multiboot
python3 scripts/inspect_fip.py path/to/bootloader.PARTITION

# So sánh với bootloader bản Stock X3_Stock_9_20191214 (nếu có)
python3 scripts/inspect_fip.py path/to/atv9_bootloader.PARTITION --compare path/to/stock_bootloader.PARTITION

# Trích xuất DTB và kiểm tra sm1_ac213_4g + node sd@ffe05000
python3 scripts/extract_dtb.py path/to/_aml_dtb.PARTITION --filter sm1_ac213_4g --decompile -o work/dtb
```

---

## 5. Xử lý sự cố thường gặp

- **Box boot thẳng vào ATV9 thay vì thẻ SD:**
  - Kiểm tra lại định dạng phân vùng đầu tiên trên thẻ phải là `FAT32` và có file `aml_autoscript`, `dtb.img`.
  - Thử đổi sang thẻ microSD khác (khuyên dùng thẻ Class 10 / U1 dung lượng 16GB–64GB, tránh đầu đọc USB nếu đang thử qua khe SD).
- **Kẹt ở logo X3 tĩnh khi boot thẻ SD:**
  - Sai file `dtb.img` cho hệ điều hành trên thẻ SD (hãy thử bản DTB S905X3 4GB khác trong thư mục `device_trees/`).
- **Muốn quay lại ATV9:**
  - Chọn **Reboot to eMMC/NAND** trong hệ điều hành trên thẻ SD, hoặc tắt máy và rút thẻ SD ra rồi bật nguồn lại.
