#!/usr/bin/env python3
"""
inspect_fip.py — Kiểm tra bootloader / FIP / U-Boot (BL33) cho Amlogic S905X3 (Eachlink X3 Mini).

Chức năng:
  - Tính SHA-256 của file bootloader/FIP.
  - Phát hiện header Amlogic FIP (@AML) và giải nén BL33 nén LZ4C (mặc định offset 0xb1980 + 0x300
    hoặc tự động quét header LZ4C / gzip).
  - Quét chuỗi trong vùng BL33/U-Boot để xác minh hỗ trợ multiboot SD:
      autoscr, fatload, mmcinfo, saveenv, update, recovery_from_sdcard,
      aml_autoscript, upgrade_key, GPIOAO_3.
  - Trích xuất toàn bộ biến `default_environment` của U-Boot (--export-env).
  - Hỗ trợ so sánh hai bản bootloader (--compare) để đối chiếu với bản Stock.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

MULTIBOOT_MARKERS = [
    "autoscr",
    "fatload",
    "mmcinfo",
    "saveenv",
    "update",
    "recovery_from_sdcard",
    "aml_autoscript",
    "upgrade_key",
    "GPIOAO_3",
]

AML_FIP_MAGIC = b"@AML"
GZIP_MAGIC = b"\x1f\x8b\x08"
LZ4C_MAGIC = b"LZ4C"
DEFAULT_BL33_OFFSET = 0xB1980 + 0x300  # 0xb1c80 trong bootloader.PARTITION của X3 Mini S905X3


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_all_offsets(data: bytes, pattern: bytes) -> list[int]:
    offsets: list[int] = []
    start = 0
    while True:
        idx = data.find(pattern, start)
        if idx == -1:
            break
        offsets.append(idx)
        start = idx + 1
    return offsets


def try_decompress_lz4c_at(data: bytes, offset: int) -> bytes | None:
    """Giải nén khối Amlogic LZ4C (4-byte magic 'LZ4C' + header hoặc raw LZ4 block/frame)."""
    try:
        import lz4.block  # type: ignore
        import lz4.frame  # type: ignore
    except ImportError:
        return None

    if offset >= len(data):
        return None

    chunk = data[offset:]

    # Trường hợp 1: Header chuẩn Amlogic LZ4C (magic 'LZ4C', theo sau là LZ4 legacy/frame hoặc block)
    if chunk[:4] == LZ4C_MAGIC:
        # Thử LZ4 frame sau header 4/8/16/32 byte hoặc LZ4 legacy (0x184C2102)
        for hdr_skip in (4, 8, 12, 16, 20, 24, 32):
            sub = chunk[hdr_skip:]
            if sub[:4] == b"\x04\x22\x4d\x18":
                try:
                    return lz4.frame.decompress(sub)
                except Exception:
                    pass
        # Amlogic BL33 LZ4C: magic(4) + uncomp_size(4) + comp_size(4) ... hoặc raw block
        for hdr_skip in (4, 8, 12, 16, 20, 24, 32, 64):
            for max_sz in (2 * 1024 * 1024, 4 * 1024 * 1024):
                try:
                    out = lz4.block.decompress(chunk[hdr_skip:], uncompressed_size=max_sz)
                    if len(out) >= 4096:
                        return out
                except Exception:
                    pass

    # Trường hợp 2: LZ4 frame chuẩn (0x184D2204) trực tiếp tại offset
    if chunk[:4] == b"\x04\x22\x4d\x18":
        try:
            return lz4.frame.decompress(chunk)
        except Exception:
            pass

    # Trường hợp 3: Raw LZ4 block tại offset (phổ biến với Amlogic FIP BL33 @ 0xb1980 + 0x300)
    # Phần cuối file bootloader thường có padding 0x00; cần cắt padding (kèm bù 0..16 byte 0x00 hợp lệ cuối block)
    trimmed_len = len(chunk.rstrip(b"\x00"))
    lengths_to_try = [len(chunk)]
    if 0 < trimmed_len < len(chunk):
        for delta in range(0, 17):
            n = trimmed_len + delta
            if n <= len(chunk):
                lengths_to_try.append(n)

    for n in lengths_to_try:
        sub = chunk[:n]
        for max_sz in (2 * 1024 * 1024, 4 * 1024 * 1024):
            try:
                out = lz4.block.decompress(sub, uncompressed_size=max_sz)
                if len(out) >= 4096:
                    return out
            except Exception:
                pass

    return None


def try_decompress_lz4c_chunks(data: bytes, bl33_offset: int | None = None) -> list[tuple[int, bytes]]:
    chunks: list[tuple[int, bytes]] = []
    tried: set[int] = set()

    candidates: list[int] = []
    if bl33_offset is not None:
        candidates.append(bl33_offset)
    candidates.append(DEFAULT_BL33_OFFSET)
    candidates.extend(find_all_offsets(data, LZ4C_MAGIC))
    candidates.extend(find_all_offsets(data, b"\x04\x22\x4d\x18"))

    for off in candidates:
        if off in tried or off >= len(data):
            continue
        tried.add(off)
        dec = try_decompress_lz4c_at(data, off)
        if dec is not None:
            chunks.append((off, dec))
    return chunks


def try_decompress_gzip_chunks(data: bytes, max_chunks: int = 8) -> list[tuple[int, bytes]]:
    chunks: list[tuple[int, bytes]] = []
    for offset in find_all_offsets(data, GZIP_MAGIC):
        if len(chunks) >= max_chunks:
            break
        try:
            decompressed = gzip.decompress(data[offset:])
            if len(decompressed) >= 1024:
                chunks.append((offset, decompressed))
        except Exception:
            continue
    return chunks


def extract_uboot_default_env(buf: bytes) -> list[str]:
    """
    Trích xuất bảng `default_environment` của U-Boot (chuỗi KEY=VALUE phân tách bằng NUL,
    kết thúc bằng double-NUL).
    """
    env_entry_re = re.compile(rb"^[A-Za-z0-9_.-]+=.*$", re.DOTALL)
    best_block: list[str] = []

    anchors = [b"bootargs=", b"bootcmd=", b"aml_autoscript", b"upgrade_key="]
    candidate_starts: set[int] = set()
    for anchor in anchors:
        for off in find_all_offsets(buf, anchor):
            candidate_starts.add(max(0, off - 8192))

    for start in sorted(candidate_starts):
        window = buf[start : min(len(buf), start + 32768)]
        parts = window.split(b"\x00")
        current: list[str] = []
        for p in parts:
            if not p:
                if len(current) > len(best_block):
                    best_block = current
                current = []
                continue
            # Mục đầu tiên của bảng có thể dính byte căn lề không in được ngay trước `bootcmd=`
            cleaned = p
            if not current:
                m = re.search(rb"([A-Za-z][A-Za-z0-9_.-]*=.*)$", p, re.DOTALL)
                if m and all(b < 32 or b >= 127 for b in p[: m.start()]):
                    cleaned = m.group(1)
            if all(32 <= b < 127 or b in (9, 10, 13) for b in cleaned) and env_entry_re.match(cleaned):
                current.append(cleaned.decode("ascii"))
            else:
                if len(current) > len(best_block):
                    best_block = current
                current = []
        if len(current) > len(best_block):
            best_block = current

    return best_block


def inspect_binary(path: Path, bl33_offset: int | None = None) -> dict[str, Any]:
    data = path.read_bytes()
    aml_offsets = find_all_offsets(data, AML_FIP_MAGIC)
    lz4_chunks = try_decompress_lz4c_chunks(data, bl33_offset=bl33_offset)
    gzip_chunks = try_decompress_gzip_chunks(data)

    search_buffers: list[tuple[str, bytes]] = [("raw", data)]
    for off, buf in lz4_chunks:
        search_buffers.append((f"lz4@0x{off:x}", buf))
    for off, buf in gzip_chunks:
        search_buffers.append((f"gzip@0x{off:x}", buf))

    markers_found: dict[str, list[str]] = {}
    for marker in MULTIBOOT_MARKERS:
        marker_bytes = marker.encode("ascii")
        sources: list[str] = []
        for src_name, buf in search_buffers:
            if marker_bytes in buf:
                sources.append(src_name)
        markers_found[marker] = sources

    env_vars: list[str] = []
    for _, buf in search_buffers:
        candidate = extract_uboot_default_env(buf)
        if len(candidate) > len(env_vars):
            env_vars = candidate

    present_count = sum(1 for v in markers_found.values() if v)
    multiboot_ready = all(
        bool(markers_found[k])
        for k in ("autoscr", "fatload", "mmcinfo", "saveenv", "aml_autoscript")
    )

    return {
        "file": str(path),
        "size_bytes": len(data),
        "sha256": sha256_bytes(data),
        "aml_fip_headers": [f"0x{o:x}" for o in aml_offsets],
        "lz4_payloads": [
            {"offset": f"0x{off:x}", "decompressed_size": len(buf), "sha256": sha256_bytes(buf)}
            for off, buf in lz4_chunks
        ],
        "gzip_payloads": [
            {"offset": f"0x{off:x}", "decompressed_size": len(buf), "sha256": sha256_bytes(buf)}
            for off, buf in gzip_chunks
        ],
        "multiboot_markers": markers_found,
        "markers_present": f"{present_count}/{len(MULTIBOOT_MARKERS)}",
        "multiboot_ready": multiboot_ready,
        "default_env_count": len(env_vars),
        "_default_env": env_vars,
    }


def print_human_report(report: dict[str, Any]) -> None:
    print(f"=== FIP / U-Boot Inspection: {report['file']} ===")
    print(f"Kích thước       : {report['size_bytes']} bytes")
    print(f"SHA-256          : {report['sha256']}")
    print(f"Header @AML      : {', '.join(report['aml_fip_headers']) or 'Không tìm thấy'}")
    if report["lz4_payloads"]:
        print("LZ4C/BL33 payloads:")
        for item in report["lz4_payloads"]:
            print(
                f"  - offset {item['offset']}, size={item['decompressed_size']} bytes, "
                f"sha256={item['sha256'][:16]}..."
            )
    if report["gzip_payloads"]:
        print("GZIP payloads    :")
        for item in report["gzip_payloads"]:
            print(
                f"  - offset {item['offset']}, size={item['decompressed_size']} bytes, "
                f"sha256={item['sha256'][:16]}..."
            )
    print(f"Default env vars : {report['default_env_count']}")
    print(f"Multiboot markers: {report['markers_present']}")
    for marker, sources in report["multiboot_markers"].items():
        status = f"OK ({', '.join(sources)})" if sources else "MISSING"
        print(f"  - {marker:<22}: {status}")
    verdict = "SẴN SÀNG MULTIBOOT SD" if report["multiboot_ready"] else "CHƯA ĐỦ DẤU HIỆU MULTIBOOT"
    print(f"Kết luận         : {verdict}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Kiểm tra Amlogic FIP / U-Boot (BL33) hỗ trợ multiboot SD cho Eachlink X3 Mini."
    )
    parser.add_argument("input", type=Path, help="Đường dẫn tới bootloader.PARTITION / UBOOT.USB / u-boot.bin")
    parser.add_argument(
        "--bl33-offset",
        type=lambda x: int(x, 0),
        default=None,
        help="Offset BL33 LZ4C tùy chỉnh (mặc định tự thử 0xb1c80 = 0xb1980 + 0x300)",
    )
    parser.add_argument(
        "--export-env",
        type=Path,
        default=None,
        help="Xuất toàn bộ biến default_environment của U-Boot ra file text",
    )
    parser.add_argument(
        "--compare",
        type=Path,
        default=None,
        help="File bootloader thứ hai để so sánh (ví dụ bản Stock X3_Stock_9_20191214)",
    )
    parser.add_argument("--json", action="store_true", help="Xuất kết quả định dạng JSON")
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"[ERROR] Không tìm thấy file: {args.input}", file=sys.stderr)
        return 1

    primary = inspect_binary(args.input, bl33_offset=args.bl33_offset)

    if args.export_env is not None:
        env_vars = primary["_default_env"]
        args.export_env.parent.mkdir(parents=True, exist_ok=True)
        args.export_env.write_text("\n".join(env_vars) + ("\n" if env_vars else ""), encoding="utf-8")
        print(f"[OK] Đã xuất {len(env_vars)} biến U-Boot default_environment -> {args.export_env}")

    primary_pub = {k: v for k, v in primary.items() if not k.startswith("_")}
    result: dict[str, Any] = {"primary": primary_pub}

    if args.compare is not None:
        if not args.compare.is_file():
            print(f"[ERROR] Không tìm thấy file so sánh: {args.compare}", file=sys.stderr)
            return 1
        secondary = inspect_binary(args.compare, bl33_offset=args.bl33_offset)
        secondary_pub = {k: v for k, v in secondary.items() if not k.startswith("_")}
        result["compare"] = secondary_pub
        result["identical_sha256"] = primary["sha256"] == secondary["sha256"]
        result["same_multiboot_markers"] = (
            {k: bool(v) for k, v in primary["multiboot_markers"].items()}
            == {k: bool(v) for k, v in secondary["multiboot_markers"].items()}
        )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print_human_report(primary_pub)
        if "compare" in result:
            print()
            print_human_report(result["compare"])
            print()
            print("=== So sánh ===")
            print(f"Trùng SHA-256 toàn file : {result['identical_sha256']}")
            print(f"Trùng bộ marker BL33    : {result['same_multiboot_markers']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
