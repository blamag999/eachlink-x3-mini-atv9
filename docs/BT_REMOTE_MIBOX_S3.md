# Mi Box S 4K (3rd Gen) BT Remote on Eachlink X3 Mini

- **Proposed fixes (runtime unverified):**
  - `config.disable_bluetooth=false` in `vendor/build.prop` (stock sets `true` despite `bt-dev = "okay"` & `persist.bluetooth.rtkcoex=true` on RTL8821CS).
  - Keeps `BluetoothRemote` + `Pumpkin` (Voice Search).
  - Installs `XiaomiRC.kl`, `Vendor_2717_Product_32b0.kl`, `32b1.kl`, `32b9.kl` to `/vendor/usr/keylayout/` (`0644`), mapping `POWER (WAKE)`, `DPAD_*`, `BACK`, `HOME` (`102` & `172`), `VOLUME_*`, `VOICE_ASSIST`, `ALL_APPS`, `GUIDE`, `TV_INPUT`.
- **Pair:** **Settings -> Remotes & Accessories -> Add accessory**, hold **Home + Apps/Live** (5–10s) within 20cm, select `XiaomiRC` / `Mi Box Remote`.
- **Debug VID/PID & Home Key (only if ADB explicitly enabled and authorized):**
```bash
adb connect <BOX_IP>:5555
adb shell dumpsys input | grep -E "Name:|Vendor:|Product:|KeyLayoutFile:"
# Optional: enable CleanYourTV HomeKeyService if Home sends KEYCODE_ALL_APPS
# Enable via Settings > Accessibility; do not overwrite other enabled services.
adb shell settings put secure accessibility_enabled 1
```
