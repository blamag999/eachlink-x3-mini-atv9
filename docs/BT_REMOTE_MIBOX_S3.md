# Hướng dẫn dùng Remote Bluetooth Xiaomi Mi Box S 4K 3rd Gen trên Eachlink X3 Mini ATV9

Tài liệu này mô tả cấu hình Bluetooth, keylayout (`.kl`) và cách ghép nối remote Bluetooth của **Xiaomi TV Box S 4K (3rd Gen — MDZ-32-AA / dòng XMRM)** trên **Eachlink X3 Mini (Amlogic S905X3, RTL8821CS)** chạy ROM tối ưu ATV9.

---

## 1. Những gì đã được cấu hình sẵn trong bộ tối ưu

1. **Bật lại Bluetooth hệ thống (`config/vendor_build.prop.patch`):**
   - ROM nền `X3MINI_ATV9_4GB_RTL8821CS_TEST.img` đặt sẵn `config.disable_bluetooth=true` trong `/vendor/build.prop` khiến `BluetoothService` bị vô hiệu hóa dù DTB `sm1_ac213_4g` đã bật `bt-dev` (`status = "okay"`) và có `persist.bluetooth.rtkcoex=true` cho chip combo RTL8821CS.
   - Bản tối ưu chuyển sang `config.disable_bluetooth=false` để bật Bluetooth đầy đủ.
   - Giữ nguyên ứng dụng `BluetoothRemote` và `Pumpkin` (Voice Search) trong hệ thống.
2. **Bổ sung Keylayout `.kl` cho Remote Xiaomi (`overlay/vendor/usr/keylayout/`):**
   - `XiaomiRC.kl`
   - `Vendor_2717_Product_32b9.kl`
   - `Vendor_2717_Product_32b1.kl`
   - `Vendor_2717_Product_32b0.kl`
   - Toàn bộ được `scripts/optimize_rom.sh` chép vào `/usr/keylayout/` của phân vùng `vendor` (quyền `0644`).
   - Map sẵn phím `POWER` (kèm cờ `WAKE`), `DPAD_*`, `BACK`, cả Linux `102` (`KEY_HOME`) & `172` (`KEY_HOMEPAGE`) về `HOME` (tránh bẫy `MOVE_HOME` của `Generic.kl`), `VOLUME_*`, `VOICE_ASSIST`/`SEARCH`, `ALL_APPS`, `GUIDE`, `TV_INPUT`, và media keys.
3. **Tương thích với CleanYourTV Launcher v3.6 (`com.gathin.tvhome`):**
   - Nếu nút Home trên remote Xiaomi gửi `KEYCODE_ALL_APPS`, có thể bật dịch vụ `HomeKeyService` tích hợp sẵn trong CleanYourTV để bắt nút Home về thẳng giao diện chính.

---

## 2. Cách ghép nối Remote Mi Box S 4K 3rd Gen lần đầu

1. Vào **Cài đặt (Settings) → Điều khiển từ xa & Phụ kiện (Remotes & Accessories) → Thêm phụ kiện (Add accessory)** trên Eachlink X3 Mini (có thể dùng chuột USB hoặc remote IR gốc ở lần ghép nối đầu tiên).
2. Đặt remote Xiaomi cách Box khoảng **10–20 cm**.
3. Nhấn và **giữ đồng thời** 2 nút **Home (hình ngôi nhà)** + **Apps / Live (hoặc nút Mi bên trái)** trong khoảng **5–10 giây** cho tới khi đèn báo trên remote nhấp nháy (chế độ pairing Bluetooth).
4. Trên màn hình TV chọn thiết bị **`XiaomiRC`** (hoặc **`Mi Box Remote`**) để hoàn tất ghép nối.

---

## 3. Kiểm tra / Tinh chỉnh VID-PID thực tế (nếu có phím chưa khớp)

Một số lô remote Xiaomi Mi Box S 3rd Gen dùng mã `Vendor` / `Product` khác nhau. Sau khi ghép nối thành công, bạn có thể kiểm tra qua ADB (cổng `5555` mở sẵn):

```bash
adb connect <IP_BOX>:5555
adb shell dumpsys input | grep -E "Name:|Vendor:|Product:|KeyLayoutFile:"
```

- Nếu thấy `KeyLayoutFile: /system/usr/keylayout/Generic.kl` và VID/PID khác (ví dụ `Vendor: 0xXXXX, Product: 0xYYYY`), chỉ cần copy `overlay/vendor/usr/keylayout/XiaomiRC.kl` thành `Vendor_XXXX_Product_YYYY.kl` (chữ thường 4 ký tự hex) trong `overlay/vendor/usr/keylayout/` rồi build lại ROM.
- Nếu muốn bật `HomeKeyService` của CleanYourTV v3.6 qua ADB để xử lý nút Home/Apps đặc thù của Xiaomi:

```bash
adb shell settings put secure enabled_accessibility_services com.gathin.tvhome/.HomeKeyService
adb shell settings put secure accessibility_enabled 1
```
