# X3MINI-ROM-HARDENING-01 — HOLD

Baseline: 6b8efe4a7f676cb3a3c5dababb4d3422cfd7ecad. Existing release v1.0-test is NO-GO: run 47783834245 logged failed APK write followed by false success. Do not erase bootloader for a system-only mod.

## Candidate policy
- Offline Linux, Python 3.11+, e2fsprogs, ampack, sparse utils, Android SDK aapt/apksigner and trusted avbtool. Pin tool versions in build evidence. Obtain original ROM from the independently reviewed source; verify exact variant, DDR/DTB and SHA-256 independently, not merely hash an unknown download.
- Build launcher separately using --commit with an independently approved SHA; pin signing certificate, verify APK hash. Debug-signed builds are not production-ready. Supply exact APK and expected digest; no implicit download.
- AVB review JSON must contain base_sha256, legacy_verity_inactive (boolean true only after actual boot/fstab analysis), and evidence (specific artifacts and findings). Inspect vbmeta descriptors, kernel command line and dm-verity. Never fabricate the review. The pipeline rejects protected partitions and AVB footers; unknown cases require manual review, not bypass.
- Work directory is unique and retained; baseline input unchanged, hashes before/after, candidate unpacked again. Only system/vendor/product may differ. No automatic flash or publishing.
- New file SELinux labels use analogous existing files; verify against actual file_contexts before hardware test. Existing files preserve mode, UID/GID and xattrs. No switch to enforcing without policy audit.
- Stock HOME is intentionally retained; choose CleanYourTV on device after boot. No destructive launcher removal until fallback is proven. Maintain stock heap and boot diagnostics, keep OTA until update behavior is reviewed; ADB TCP default -1 needs runtime confirmation.

## Required evidence before release
1. Run python3 -m unittest discover -s tests -v on Linux with e2fsprogs; require synthetic integration and negative tests PASS, no skips.
2. Audit actual base and APK, build locally, inspect retained report.json, avb-info.txt, apk-badging.txt and images. Verify metadata and all unchanged partitions independently. If baseline ext4 is inconsistent, investigate; never blindly repair source.
3. Back up existing device partitions/bootloader/keys and data using device-appropriate read-only methods when accessible; verify hashes and recovery route. Do not flash if hardware variant or recovery capability is unknown.
4. Test first boot, HOME selection and fallback, HDMI/audio/CEC, Play Store/login, DRM, LAN/Wi-Fi, BT remote/voice/reconnect, suspend/wake, USB/SD, 3 cold boots. Compare PSS, MemAvailable, zram, boot time and temperature against stock. Keep Armbian DTB work separate.
5. Publish a new immutable version only after local and device acceptance and explicit owner approval. No CI, merge, release or live device changes without approval.

## Status
Implementation candidate only. Added mocked failure regression cases and synthetic ext4 fixture; not executed in the editor environment (missing tools and no Git clone access). Real ext4, real firmware build, AVB baseline review and device tests pending. Workflow reduced to manual tests only; existing release untouched.
