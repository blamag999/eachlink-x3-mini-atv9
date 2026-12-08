# Eachlink X3 Mini (S905X3) — ATV9 Optimization

> **HOLD / NO-GO:** Release v1.0-test (2026-12-07) failed to write CleanYourTV APK despite successful CI. Do not flash. This branch contains unvalidated hardening changes, not a tested ROM. See [hardening plan](docs/ROM_HARDENING.md).

Config, extracted firmware specs, and build scripts for **Eachlink X3 Mini** (S905X3 SM1, 4GB DDR3, RTL8821CS). No `.img` binaries stored in Git.

## Recorded Base Specs (hardware validation pending)
| Item | Details |
| :--- | :--- |
| **Base ROM** | `X3MINI_ATV9_4GB_RTL8821CS_TEST.img` ([GDrive](https://drive.google.com/file/d/1B8bGFM4O1OoUWFZeaRmRBrYXtsngOu6i/view)) — DaivietPDA `20201129`, OEM `yxt-rd01` |
| **OS / ABI** | Android 9 (API 28), `armeabi-v7a`, `userdebug`, Project Treble |
| **DTB** | `sm1_ac213_4g` (`sd@ffe05000` = `okay`, see `extracted/sm1_ac213_4g.dts`) |
| **U-Boot (BL33)** | Static SD multiboot indicators (`autoscr`, `fatload`, `mmcinfo`, `saveenv`, `aml_autoscript`, `upgrade_key=GPIOAO_3`), BL33 comparison recorded in prior analysis; hardware boot not verified |

> **Warning:** Never use `BL2` or `DTB` from `X3_Stock_9_20191214` (incompatible DDR3 RAM init & missing `sm1_ac213_4g`).

## Candidate workflow (local only)
- Conservative debloat; retain original HOME, accessibility, setup, OTA, TV providers and boot diagnostics until hardware tests.
- CleanYourTV installed as regular system app; choose HOME manually after boot. No claim of default activation.
- Original Dalvik heap; disable ADB TCP by default (verify runtime). Bluetooth keylayout remains experimental.
- Read [ROM_HARDENING.md](docs/ROM_HARDENING.md) before building. No CI, flash or release authorization is implied.

```bash
./scripts/optimize_rom.sh --dry-run
python3 -m unittest discover -s tests -v
./scripts/build_cleanyourtv.sh --commit "$LAUNCHER_COMMIT" -o CleanYourTV.apk
./scripts/optimize_rom.sh -i base.img -o candidate.img --base-sha256 "$BASE_SHA256" --launcher-apk CleanYourTV.apk --launcher-sha256 <approved-sha> --avb-review review.json
```
