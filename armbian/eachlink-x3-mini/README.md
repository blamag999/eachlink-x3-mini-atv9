# Eachlink X3 Mini 4 GB DDR3 trên Armbian

Bản thử nghiệm cho Ophub Armbian 26.11.0 Bookworm ARM64, kernel 6.12.120. Bản này dựa trên `meson-sm1-x96-max-plus-a100.dtb` từ image Ophub `Armbian_26.11.0_amlogic_s905x3_bookworm_6.12.120_server_2026.12.01.img.gz`, đối chiếu với [DTS ATV9 sm1_ac213_4g](../../extracted/sm1_ac213_4g.dts). [Bản phát hành Ophub](https://github.com/ophub/amlogic-s9xxx-armbian/releases/tag/Armbian_bookworm_arm64_server_2026.12) Chưa boot thử trên thiết bị thật.

1. Ghi image Armbian đã kiểm tra SHA-256 lên microSD. Sao lưu uEnv.txt gốc trên phân vùng FAT32 BOOT.
2. Chép dtb/amlogic/meson-sm1-eachlink-x3-mini.dtb từ thư mục boot của gói vào dtb/amlogic/ trên phân vùng BOOT.
3. Trong uEnv.txt của thẻ, đổi riêng dòng FDT thành `FDT=/dtb/amlogic/meson-sm1-eachlink-x3-mini.dtb`. Có thể dùng uEnv.txt đi kèm nếu thẻ được ghi đúng image đã nêu và chưa chỉnh UUID. Giữ các tham số root của thẻ nếu đã có chỉnh sửa.
4. Dùng quy trình boot SD của ATV9. Khi kích hoạt lần đầu, aml_autoscript của Ophub có thể lưu bootcmd qua saveenv. Trong đợt thử, chạy Armbian trên microSD và tránh armbian-install.

## Các chỉnh sửa

- RAM được khai báo đến 0xF0000000 như DTS ATV9. Linux dùng vùng từ 0x00100000 đến trước 0xF0000000, khoảng 3,75 GiB trước vùng dành riêng. Hai vùng secure monitor và CMA của Linux được giữ theo DTB nền. Dùng riêng cho biến thể 4 GB có ATV9 nhận đủ RAM.
- Ethernet tài liệu hóa theo PHY nội RMII của DTB A100, phù hợp với dấu hiệu internal_phy trong DTS ATV9.
- Khe SD dùng polling vì chưa đo cực tính chân GPIOC_7. Tắt hai LED và các phím GPIO của bo mạch A100.
- Giữ xung PWM_E cho SDIO, chuyển Wi-Fi enable sang GPIOX_7 và để rtw88 dò RTL8821CS theo ID SDIO. Tắt cấu hình Bluetooth Broadcom của A100. Bluetooth Realtek và các ngoại vi khác như HDMI, âm thanh và eMMC vẫn cần xác nhận trên box.
- Nếu U-Boot thay đổi vùng RAM trước khi chuyển cho Linux, cần lấy DTB đang chạy và log boot để biết DTB nào thực sự được dùng. Cấu hình không có mem= ép dung lượng.

## Xác minh sau khi boot

```sh
tr -d '\000' </proc/device-tree/model; echo
free -h
cat /proc/cmdline
od -An -tx1 /proc/device-tree/memory@0/linux,usable-memory
sudo dmesg | grep -Ei 'Memory:|reserved mem|cma|mmc|stmmac|rtw'
lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS
ip -br link
```

Model dự kiến là Eachlink X3 Mini (4GB DDR3). Nếu vẫn thấy khoảng 2 GiB, gửi các đầu ra trên. Nếu model khác, kiểm tra FDT trong uEnv.txt và luồng chọn thiết bị boot. Nếu model đúng nhưng dung lượng vẫn sai, đối chiếu sơ đồ RAM kernel nhận được với log U-Boot và dung lượng ATV9. Tránh ép mem=4G vì vùng địa chỉ đó có thể bao gồm vùng dành riêng hoặc MMIO.

DTB đã được biên dịch và đọc lại để xác nhận model, RAM, PHY nội, GPIO SDIO và các vùng bảo lưu. Kiểm tra SHA-256 bằng `sha256sum -c SHA256SUMS` từ thư mục này. Có thể biên dịch lại bằng `dtc -q -I dts -O dtb -o boot/dtb/amlogic/meson-sm1-eachlink-x3-mini.dtb meson-sm1-eachlink-x3-mini.dts`.
