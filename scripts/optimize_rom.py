#!/usr/bin/env python3
"""Build a candidate only; never flash or publish."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from ext4_safe import Ext4, EditError, checked_path

ROOT = Path(__file__).resolve().parent.parent
PARTS = ("system", "vendor", "product")
MUTABLE = {x + ".PARTITION" for x in PARTS}
REQUIRED = MUTABLE | {"DDR.USB", "UBOOT.USB", "bootloader.PARTITION",
                      "_aml_dtb.PARTITION", "aml_sdc_burn.UBOOT",
                      "boot.PARTITION", "recovery.PARTITION", "vbmeta.PARTITION"}
HOME = re.compile(r"/(?:system/)?(?:priv-)?app/(?:TVLauncher|TvLauncher|LeanbackLauncher|ATVLauncher|MboxLauncher)(?:/|$)")
PACKAGE = "com.gathin.tvhome"
LAUNCHER = "/system/app/CleanYourTV/CleanYourTV.apk"


def run(*args, allowed=(0,), capture=False):
    print("+", " ".join(map(str, args)), flush=True)
    p = subprocess.run(list(map(str, args)), text=True,
                       stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None,
                       env={**os.environ, "LC_ALL": "C"})
    if p.returncode not in allowed:
        raise EditError(f"Command failed ({p.returncode}): {args}: {p.stdout or ''}")
    return p.stdout or ""


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_digest(path, expected):
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected or "") or digest(path) != expected.lower():
        raise EditError(f"SHA-256 mismatch: {path}")


def manifest(root):
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise EditError(f"Unexpected unpacked item: {p}")
        if p.is_file():
            result[p.relative_to(root).as_posix()] = digest(p)
    return result


def check_delta(before, after, allowed):
    changed = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}
    if before.keys() != after.keys() or changed - allowed:
        raise EditError(f"Unexpected image changes: {sorted(changed)}")
    return sorted(changed)


def lines(path):
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            yield line


def plan(config):
    tasks = {p: [] for p in PARTS}
    for line in lines(config / "debloat.list"):
        part, sep, path = line.partition(":")
        checked_path(path)
        if not sep or part not in tasks:
            raise EditError(f"Invalid debloat entry: {line}")
        pattern = {"system": r"/system/(?:priv-)?app/[^/]+",
                   "vendor": r"/etc/bootvideo(?:\.zip)?",
                   "product": r"/app/[^/]+"}[part]
        if not re.fullmatch(pattern, path) or HOME.search(path):
            raise EditError(f"Forbidden removal: {line}")
        tasks[part].append(path)
    return tasks


def patch_props(data, patch):
    original = data.decode("utf-8").splitlines()
    for line in lines(patch):
        op, sep, value = line.partition(":")
        key, eq, val = value.partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_.-]+", key) or (
                op == "SET" and not eq) or (op == "DEL" and eq) or op not in ("SET", "DEL"):
            raise EditError(f"Malformed property patch: {line}")
        original = [x for x in original if x.split("=", 1)[0].strip() != key]
        if op == "SET":
            original.append(key + "=" + val)
    return ("\n".join(original) + "\n").encode()


def validate_apk(apk):
    run("apksigner", "verify", "--min-sdk-version", "28", "--print-certs", apk)
    info = run("aapt", "dump", "badging", apk, capture=True)
    pkg = re.search(r"^package: name='([^']+)'", info, re.M)
    sdk = re.search(r"^sdkVersion:'(\d+)'", info, re.M)
    if not pkg or pkg[1] != PACKAGE or not sdk or int(sdk[1]) > 28:
        raise EditError("Wrong package or minSdk")
    abi = re.search(r"^native-code: (.+)$", info, re.M)
    if abi and "'armeabi-v7a'" not in abi[1] and "'armeabi'" not in abi[1]:
        raise EditError("APK lacks 32-bit ARM ABI")
    xml = run("aapt", "dump", "xmltree", apk, "AndroidManifest.xml", capture=True)
    # Require the actual HOME and DEFAULT declarations in one MAIN filter.
    blocks = []
    for m in re.finditer(r"(?m)^( +)E: intent-filter\b[^\n]*\n", xml):
        indent = len(m[1])
        children = []
        for line in xml[m.end():].splitlines():
            if line.strip() and len(line) - len(line.lstrip()) <= indent:
                break
            children.append(line)
        blocks.append("\n".join(children))
    if not any(all('"' + s + '"' in b for s in (
            "android.intent.action.MAIN", "android.intent.category.HOME",
            "android.intent.category.DEFAULT")) for b in blocks):
        raise EditError("HOME intent missing")
    return info


def verify_avb(unpacked, raw_images, review, base_hash):
    # Never alter vbmeta/boot to bypass verification. A reviewed baseline is mandatory.
    evidence = json.loads(review.read_text())
    if (evidence.get("base_sha256") != base_hash or
            evidence.get("legacy_verity_inactive") is not True or
            not str(evidence.get("evidence", "")).strip()):
        raise EditError("Missing SHA-bound legacy dm-verity review")
    info = run("avbtool", "info_image", "--image", unpacked / "vbmeta.PARTITION", capture=True)
    flags = re.search(r"^Flags:\s+(\d+)\s*$", info, re.M)
    if not flags or "Descriptors:" not in info or int(flags[1]) not in (0, 1, 2, 3):
        raise EditError("Unknown AVB flags")
    # Conservative: require no affected descriptors or chains unless the
    # source already explicitly disables verification (flag 2).
    if not int(flags[1]) & 2:
        names = re.findall(r"Partition Name:\s*(\S+)", info)
        if "Chain Partition descriptor" in info or any(
                n.removesuffix("_a").removesuffix("_b") in PARTS for n in names):
            raise EditError("Source AVB protects modified partitions; stop for review")
    for raw in raw_images.values():
        with raw.open("rb") as f:
            f.seek(-64, os.SEEK_END)
            if f.read(4) == b"AVBf":
                raise EditError(f"AVB footer requires separate layout review: {raw}")
    return info


def to_raw(src, dst):
    with src.open("rb") as f:
        sparse = f.read(4) == b"\x3a\xff\x26\xed"
    if sparse:
        run("simg2img", src, dst)
    else:
        shutil.copyfile(src, dst)
    with dst.open("rb") as f:
        f.seek(1080)
        if f.read(2) != b"\x53\xef":
            raise EditError(f"Not ext4: {src}")
    return sparse


def fsck(raw):
    run("e2fsck", "-fy", raw, allowed=(0, 1))
    run("e2fsck", "-fn", raw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-i", "--input", type=Path)
    p.add_argument("-o", "--output", type=Path)
    p.add_argument("--base-sha256")
    p.add_argument("--launcher-apk", type=Path)
    p.add_argument("--launcher-sha256")
    p.add_argument("--avb-review", type=Path)
    p.add_argument("-w", "--work-dir", type=Path)
    p.add_argument("--config-dir", type=Path, default=ROOT / "config")
    p.add_argument("--overlay-dir", type=Path, default=ROOT / "overlay")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--keep-work", action="store_true", help="Evidence is always retained")
    a = p.parse_args()
    tasks = plan(a.config_dir)
    if a.dry_run:
        print(json.dumps(tasks, indent=2))
        print("PLAN ONLY: not a firmware validation")
        return
    if not all((a.input, a.output, a.base_sha256, a.launcher_apk,
                a.launcher_sha256, a.avb_review)):
        p.error("Input/output, independently approved hashes, launcher APK and AVB review required")
    for tool in ("ampack", "simg2img", "img2simg", "debugfs", "e2fsck",
                 "aapt", "apksigner", "avbtool"):
        if shutil.which(tool) is None:
            raise EditError(f"Missing tool: {tool}")
    src, output, apk = (x.resolve() for x in (a.input, a.output, a.launcher_apk))
    if output.exists() or not output.parent.is_dir() or output in (src, apk):
        raise EditError("Output must be a new file in an existing directory")
    verify_digest(src, a.base_sha256)
    verify_digest(apk, a.launcher_sha256)
    if a.work_dir:
        a.work_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="x3-candidate-", dir=a.work_dir))
    print(f"Evidence retained: {work}", flush=True)
    apk_copy = work / "launcher.apk"
    shutil.copyfile(apk, apk_copy)
    verify_digest(apk_copy, a.launcher_sha256)
    (work / "apk-badging.txt").write_text(validate_apk(apk_copy))
    unpacked = work / "unpacked"
    unpacked.mkdir()
    run("ampack", "unpack", src, unpacked)
    verify_digest(src, a.base_sha256)
    before = manifest(unpacked)
    (work / "baseline.json").write_text(json.dumps(before, indent=2))
    if not REQUIRED <= before.keys():
        raise EditError(f"Missing expected items: {sorted(REQUIRED - before.keys())}")
    raw_images = {part: work / (part + ".ext4") for part in PARTS}
    sparse = {part: to_raw(unpacked / (part + ".PARTITION"), raw)
              for part, raw in raw_images.items()}
    (work / "avb-info.txt").write_text(verify_avb(
        unpacked, raw_images, a.avb_review, a.base_sha256.lower()))
    for part, raw in raw_images.items():
        run("e2fsck", "-fn", raw)
        image = Ext4(raw)
        if part == "system":
            # Existing Chrome paths are known from the 2026-12-07 build log;
            # abort if layout or labels do not match. Do not delete stock HOME.
            image.mkdir("/system/app/CleanYourTV", "/system/app/Chrome")
            image.replace(LAUNCHER, apk_copy.read_bytes(), "/system/app/Chrome/Chrome.apk")
            image.replace("/system/build.prop", patch_props(
                image.read("/system/build.prop"), a.config_dir / "system_build.prop.patch"))
        elif part == "vendor":
            image.replace("/build.prop", patch_props(
                image.read("/build.prop"), a.config_dir / "vendor_build.prop.patch"))
            kl_dir = a.overlay_dir / "vendor/usr/keylayout"
            files = sorted(kl_dir.glob("*.kl"))
            if len(files) != 4:
                raise EditError("Expected four remote keylayouts")
            image.require("/usr/keylayout", "directory")
            # Generic.kl is the analogous file, not a guessed context.
            for kl in files:
                image.replace("/usr/keylayout/" + kl.name, kl.read_bytes(),
                              "/usr/keylayout/Generic.kl")
        for path in tasks[part]:
            image.remove(path)
        fsck(raw)
        for path in tasks[part]:
            if image.stat(path) is not None:
                raise EditError(f"Debloat failed after fsck: {path}")
        if part == "system" and image.read(LAUNCHER) != apk_copy.read_bytes():
            raise EditError("Launcher missing after fsck")
        dst = unpacked / (part + ".PARTITION")
        if sparse[part]:
            dst.unlink()
            run("img2simg", raw, dst)
        else:
            shutil.copyfile(raw, dst)
    modified = manifest(unpacked)
    changed = check_delta(before, modified, MUTABLE)
    candidate = work / "candidate.img"
    run("ampack", "pack", "--verify", unpacked, candidate)
    reopened = work / "reopened"
    reopened.mkdir()
    run("ampack", "unpack", candidate, reopened)
    if manifest(reopened) != modified:
        raise EditError("Repacked content differs from verified input")
    for part in PARTS:
        reopened_raw = work / (part + ".reopened.ext4")
        to_raw(reopened / (part + ".PARTITION"), reopened_raw)
        run("e2fsck", "-fn", reopened_raw)
        if part == "system" and Ext4(reopened_raw).read(LAUNCHER) != apk_copy.read_bytes():
            raise EditError("Final ROM launcher read-back failed")
    report = {"status": "OFFLINE_CANDIDATE_ONLY", "base_sha256": digest(src),
              "launcher_sha256": digest(apk_copy), "candidate_sha256": digest(candidate),
              "changed": changed, "before": before, "after": modified,
              "hardware_test": "NOT_RUN"}
    (work / "report.json").write_text(json.dumps(report, indent=2))
    # Atomic no-overwrite output, including across filesystems.
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".x3-", delete=False) as f:
        staged = Path(f.name)
    try:
        shutil.copyfile(candidate, staged)
        if digest(staged) != report["candidate_sha256"]:
            raise EditError("Output copy mismatch")
        os.link(staged, output)
    finally:
        staged.unlink(missing_ok=True)
    print(f"OFFLINE CANDIDATE ONLY: {output}; see {work / 'report.json'}")


if __name__ == "__main__":
    try:
        main()
    except (EditError, OSError, ValueError) as error:
        raise SystemExit(f"FAIL: {error}")
