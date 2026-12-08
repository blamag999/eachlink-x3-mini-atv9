#!/usr/bin/env python3
"""Strict offline ext4 editor. Never treat debugfs exit 0 as proof of success."""
import os
import re
import subprocess
import tempfile
from pathlib import Path


class EditError(RuntimeError):
    pass


def checked_path(path):
    if path == "/":
        return path
    if not re.fullmatch(r"/(?:[A-Za-z0-9_.+-]+/)*[A-Za-z0-9_.+-]+", path):
        raise EditError(f"Unsupported image path: {path}")
    if any(x in (".", "..") for x in path.split("/")):
        raise EditError(f"Unsafe image path: {path}")
    return path


class Ext4:
    def __init__(self, image):
        self.image = str(image)

    def command(self, cmd, *, write=False, missing=False):
        p = subprocess.run(["debugfs", *(["-w"] if write else []),
                            "-R", cmd, self.image], capture_output=True,
                           text=True, env={**os.environ, "LC_ALL": "C"})
        err = "\n".join(x for x in p.stderr.splitlines()
                        if not re.fullmatch(r"debugfs \d[\w. -]* \([^)]+\)", x.strip()))
        if missing and p.returncode == 0 and not p.stdout.strip() and re.search(
                r"File not found by ext2_lookup", err) and len(err.splitlines()) == 1:
            return None
        if p.returncode or err.strip():
            raise EditError(f"debugfs {cmd}: {p.returncode}: {err or p.stdout}")
        return p.stdout

    def stat(self, path):
        out = self.command("stat " + checked_path(path), missing=True)
        if out is None:
            return None
        m = re.search(r"Inode:\s+(\d+)\s+Type:\s+(\w+)\s+Mode:\s+0?([0-7]+)", out)
        u = re.search(r"User:\s+(\d+)\s+Group:\s+(\d+)", out)
        if not m or not u:
            raise EditError(f"Unrecognized stat: {path}: {out}")
        return (m[2], int(m[3], 8), int(u[1]), int(u[2]))

    def require(self, path, kind):
        meta = self.stat(path)
        if meta is None or meta[0] != kind:
            raise EditError(f"Expected {kind}: {path}, got {meta}")
        return meta

    def read(self, path):
        self.require(path, "regular")
        with tempfile.TemporaryDirectory(prefix="x3read-", dir="/tmp") as tmp:
            dst = Path(tmp) / "data"
            self.command(f"dump {path} {dst}")
            if not dst.is_file():
                raise EditError(f"Dump missing: {path}")
            return dst.read_bytes()

    def attrs(self, path):
        self.stat(path)
        out = self.command("ea_list " + path)
        names = []
        for line in out.splitlines():
            if not line.strip() or line.strip() == "Extended attributes:":
                continue
            m = re.match(r"\s+([A-Za-z0-9_.-]+)\s+\(\d+\)", line)
            if not m:
                raise EditError(f"Unrecognized xattr list: {path}: {line}")
            names.append(m[1])
        result = {}
        with tempfile.TemporaryDirectory(prefix="x3ea-", dir="/tmp") as tmp:
            for idx, name in enumerate(names):
                dst = Path(tmp) / str(idx)
                self.command(f"ea_get -f {dst} {path} {name}")
                if not dst.is_file():
                    raise EditError(f"xattr read failed: {path} {name}")
                result[name] = dst.read_bytes()
        return result

    def set_meta(self, path, meta, attrs):
        kind, mode, uid, gid = meta
        if kind not in ("directory", "regular"):
            raise EditError(f"Unsupported inode type: {kind}")
        mode |= 0o40000 if kind == "directory" else 0o100000
        for field, value in (("mode", oct(mode)), ("uid", str(uid)), ("gid", str(gid))):
            if field == "mode":
                value = "0" + format(mode, "o")
            self.command(f"set_inode_field {path} {field} {value}", write=True)
        with tempfile.TemporaryDirectory(prefix="x3ea-", dir="/tmp") as tmp:
            for idx, (name, data) in enumerate(attrs.items()):
                src = Path(tmp) / str(idx)
                src.write_bytes(data)
                self.command(f"ea_set -f {src} {path} {name}", write=True)
        if self.stat(path) != meta or self.attrs(path) != attrs:
            raise EditError(f"Metadata mismatch: {path}")

    def remove(self, path):
        if path == "/":
            raise EditError("Refuse to remove image root")
        meta = self.stat(path)
        if meta is None:
            print(f"ABSENT {path}", flush=True)
            return
        if meta[0] == "directory":
            out = self.command("ls -p " + path)
            for line in out.splitlines():
                if not line.strip():
                    continue
                fields = line.split("/")
                if len(fields) != 8 or fields[0] or fields[-1]:
                    raise EditError(f"Unrecognized directory entry: {line}")
                name = fields[5]
                if name not in (".", ".."):
                    self.remove(checked_path(path + "/" + name))
            self.command("rmdir " + path, write=True)
        else:
            self.command("rm " + path, write=True)
        if self.stat(path) is not None:
            raise EditError(f"Deletion failed: {path}")
        print(f"REMOVED {path}", flush=True)

    def label(self, ref):
        label = self.attrs(ref).get("security.selinux")
        if not label:
            raise EditError(f"Missing SELinux context on reference: {ref}")
        return {"security.selinux": label}

    def mkdir(self, path, ref):
        checked_path(path)
        self.require(str(Path(path).parent), "directory")
        self.require(ref, "directory")
        attrs = self.label(ref)
        meta = self.stat(path)
        if meta is None:
            self.command("mkdir " + path, write=True)
            self.set_meta(path, ("directory", 0o755, 0, 0), attrs)
        else:
            self.require(path, "directory")
            if meta != ("directory", 0o755, 0, 0) or self.attrs(path) != attrs:
                raise EditError(f"Unexpected existing directory: {path}")

    def replace(self, path, data, ref=None):
        checked_path(path)
        self.require(str(Path(path).parent), "directory")
        meta = self.stat(path)
        if meta is not None:
            self.require(path, "regular")
            attrs = self.attrs(path)
            if not attrs.get("security.selinux"):
                raise EditError(f"Missing original SELinux context: {path}")
            self.remove(path)
        else:
            if ref is None:
                raise EditError(f"Missing required file: {path}")
            self.require(ref, "regular")
            meta = ("regular", 0o644, 0, 0)
            attrs = self.label(ref)
        with tempfile.TemporaryDirectory(prefix="x3write-", dir="/tmp") as tmp:
            src = Path(tmp) / "data"
            src.write_bytes(data)
            self.command(f"write {src} {path}", write=True)
        self.require(path, "regular")
        self.set_meta(path, meta, attrs)
        if self.read(path) != data:
            raise EditError(f"Read-back mismatch: {path}")
        print(f"VERIFIED {path}", flush=True)
