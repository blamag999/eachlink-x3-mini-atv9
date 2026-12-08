# Repo Rules (`eachlink-x3-mini-atv9`)

- **Review First:** Evaluate partition, bootloader, DTB, and app changes before building ROMs.
- **Keep BL2 & DTB:** Never replace `BL2` or `DTB` with `X3_Stock_9_20191214` (breaks 4GB DDR3 RAM init and `sm1_ac213_4g`).
- **32-bit ABI Only:** Target is ATV9 `armeabi-v7a`; prebundled APKs must support `armeabi-v7a`.
- **Bluetooth & Remote:** Keep `config.disable_bluetooth=false`, `persist.bluetooth.rtkcoex=true`, `BluetoothRemote`, and `Vendor_2717` / `XiaomiRC.kl` keylayouts.
- **No Large Binaries in Git:** Keep `.img`, `.rar`, `.zip`, `.apk` (>100 MB) out of Git; publish outputs via GitHub Releases.
- **SELinux & `ext4`:** Preserve contexts on loop-mounted partitions and set `0644` / `security.selinux` on added files.
- **Token-Optimized Docs:** Keep `AGENTS.md`, `README.md`, and `docs/*` concise (tables/bullets, zero fluff, no duplicate prose) to minimize token usage.

- **HOLD:** v1.0-test is NO-GO. No Actions, firmware release, merge or live flash without owner approval. Local real-image and hardware acceptance required. Preserve original HOME until tested; reject unknown AVB states.
