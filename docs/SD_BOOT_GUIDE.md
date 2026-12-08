# Dual-Boot SD Card Guide (Eachlink X3 Mini)

- **Static indicators only (not hardware verified):** `sm1_ac213_4g` (`sd@ffe05000` = `okay`), BL33 multiboot active (`autoscr`, `fatload`, `mmcinfo`, `saveenv`, `aml_autoscript`, `GPIOAO_3`), ADB TCP disabled by default in candidate.
- **Warning:** Do NOT use `BL2` or `DTB` from `X3_Stock_9_20191214` (breaks DDR3 4GB init).
- **SD Prep (CoreELEC / EmuELEC / Armbian S905X3):**
  1. Flash image to MicroSD (16–64GB Class 10/U1).
  2. On `FAT32` boot partition: copy S905X3 4GB DTB (e.g. `sm1_s905x3_4g.dtb`) to `dtb.img`; ensure `aml_autoscript` exists.
- **First-Time Activation (experimental; verify recovery and back up U-Boot environment before any saveenv):**
  - **Method 1 (ADB, only if explicitly enabled and authorized):** `adb connect <BOX_IP>:5555 && adb reboot update`
  - **Method 2 (Hardware):** Unplug power -> insert SD -> hold Reset inside **AV port** (`GPIOAO_3`) -> plug power for 5–8s.
- **Verify BL33/DTB:**
```bash
python3 scripts/inspect_fip.py bootloader.PARTITION --compare stock_bootloader.PARTITION
python3 scripts/extract_dtb.py _aml_dtb.PARTITION --filter sm1_ac213_4g --decompile -o work/dtb
```
- **Troubleshoot:** Boots to ATV9 -> check `FAT32` + `aml_autoscript`/`dtb.img`/SD card. Stuck on X3 logo -> wrong `dtb.img`. Return to ATV9 -> remove SD or reboot to eMMC.
