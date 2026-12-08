import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from ext4_safe import Ext4, EditError, checked_path
from optimize_rom import check_delta, patch_props, plan, fsck, ROOT


class SafetyTests(unittest.TestCase):
    def test_false_success(self):
        result = subprocess.CompletedProcess([], 0, "", "debugfs 1.47.0 (5-Feb-2023)\nwrite: File not found by ext2_lookup\n")
        with patch("ext4_safe.subprocess.run", return_value=result):
            with self.assertRaises(EditError):
                Ext4("test").command("write /tmp/apk /missing", write=True)

    def test_missing_stat(self):
        result = subprocess.CompletedProcess([], 0, "", "debugfs 1.47.0 (5-Feb-2023)\n/missing: File not found by ext2_lookup while looking up \"/missing\"\n")
        with patch("ext4_safe.subprocess.run", return_value=result):
            self.assertIsNone(Ext4("test").stat("/missing"))

    def test_unexpected_error(self):
        result = subprocess.CompletedProcess([], 0, "", "debugfs 1.47.0 (5-Feb-2023)\nPermission denied\n")
        with patch("ext4_safe.subprocess.run", return_value=result):
            with self.assertRaises(EditError):
                Ext4("test").stat("/missing")

    def test_protected_partition(self):
        with self.assertRaises(EditError):
            check_delta({"DDR.USB": "a"}, {"DDR.USB": "b"}, {"system.PARTITION"})

    def test_missing_partition(self):
        with self.assertRaises(EditError):
            check_delta({"system.PARTITION": "a"}, {}, {"system.PARTITION"})

    def test_fsck_unrecoverable(self):
        with patch("optimize_rom.subprocess.run", return_value=subprocess.CompletedProcess([], 4, "")):
            with self.assertRaises(EditError):
                fsck("image")

    def test_root_removal(self):
        with self.assertRaises(EditError):
            Ext4("test").remove("/")

    def test_path_traversal(self):
        with self.assertRaises(EditError):
            checked_path("/system/../boot")

    def test_config(self):
        self.assertIn("/system/app/Chrome", plan(ROOT / "config")["system"])

    def test_bad_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "patch"
            p.write_text("SET:bad\n")
            with self.assertRaises(EditError):
                patch_props(b"a=b\n", p)

    def test_props(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "patch"
            p.write_text("SET:a=2\nDEL:b\n")
            self.assertEqual(patch_props(b"a=1\na=3\nb=x\nc=4\n", p), b"c=4\na=2\n")


class RealExt4Tests(unittest.TestCase):
    def test_roundtrip(self):
        # Deliberately fail if tools are missing: no silent skip for acceptance.
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "image"
            raw.touch()
            with raw.open("wb") as f:
                f.truncate(32 * 1024 * 1024)
            subprocess.run(["mke2fs", "-q", "-t", "ext4", "-F", raw], check=True)
            fs = Ext4(raw)
            fs.command("mkdir /ref", write=True)
            src = Path(tmp) / "data"
            src.write_bytes(b"old")
            fs.command(f"write {src} /ref/example", write=True)
            fs.set_meta("/ref", ("directory", 0o755, 0, 0), {"security.selinux": b"u:object_r:system_file:s0\0"})
            fs.set_meta("/ref/example", ("regular", 0o644, 0, 0), {"security.selinux": b"u:object_r:system_file:s0\0", "user.test": b"keep"})
            fs.mkdir("/new", "/ref")
            fs.replace("/new/app", b"apk", "/ref/example")
            fs.replace("/ref/example", b"new")
            self.assertEqual(fs.read("/ref/example"), b"new")
            self.assertEqual(fs.attrs("/ref/example")["user.test"], b"keep")
            self.assertEqual(fs.read("/new/app"), b"apk")
            fs.remove("/new")
            self.assertIsNone(fs.stat("/new"))
            subprocess.run(["e2fsck", "-fn", raw], check=True)


if __name__ == "__main__":
    unittest.main()
