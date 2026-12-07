#!/usr/bin/env python3
"""
inspect_fip.py — Kiểm tra bootloader / FIP / U-Boot (BL33) cho Amlogic S905X3 (Eachlink X3 Mini).

Chức năng:
  - Tính SHA-256 của file bootloader/FIP.
  - Phát hiện header Amlogic FIP (@AML) và các phân đoạn nén (gzip) nếu có.
  - Quét chuỗi trong vùng BL33/U-Boot để xác minh hỗ trợ multiboot SD:
      autoscr, fatload, mmcinfo, saveenv, update, recovery_from_sdcard,
      aml_autoscript, upgrade_key, GPIOAO_3.
  - Hỗ trợ so sánh hai bản bootloader (--compare) để đối chiếu với bản Stock.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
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


def try_decompress_gzip_chunks(data: bytes, max_chunks: int = 8) -> list[tuple[int, bytes]]:
    """Thử giải nén các khối gzip nhúng trong FIP/bootloader (nếu BL33 bị nén)."""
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


def inspect_binary(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    aml_offsets = find_all_offsets(data, AML_FIP_MAGIC)
    gzip_chunks = try_decompress_gzip_chunks(data)

    # Gộp buffer gốc và các vùng gzip giải nén được để quét chuỗi U-Boot (BL33)
    search_buffers: list[tuple[str, bytes]] = [("raw", data)]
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
        "gzip_payloads": [
            {"offset": f"0x{off:x}", "decompressed_size": len(buf), "sha256": sha256_bytes(buf)}
            for off, buf in gzip_chunks
        ],
        "multiboot_markers": markers_found,
        "markers_present": f"{present_count}/{len(MULTIBOOT_MARKERS)}",
        "multiboot_ready": multiboot_ready,
    }


def print_human_report(report: dict[str, Any]) -> None:
    print(f"=== FIP / U-Boot Inspection: {report['file']} ===")
    print(f"Kích thước       : {report['size_bytes']} bytes")
    print(f"SHA-256          : {report['sha256']}")
    print(f"Header @AML      : {', '.join(report['aml_fip_headers']) or 'Không tìm thấy'}")
    if report["gzip_payloads"]:
        print("GZIP payloads    :")
        for item in report["gzip_payloads"]:
            print(
                f"  - offset {item['offset']}, size={item['decompressed_size']} bytes, "
                f"sha256={item['sha256'][:16]}..."
            )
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

    primary = inspect_binary(args.input)
    result: dict[str, Any] = {"primary": primary}

    if args.compare is not None:
        if not args.compare.is_file():
            print(f"[ERROR] Không tìm thấy file so sánh: {args.compare}", file=sys.stderr)
            return 1
        secondary = inspect_binary(args.compare)
        result["compare"] = secondary
        result["identical_sha256"] = primary["sha256"] == secondary["sha256"]
        result["same_multiboot_markers"] = (
            {k: bool(v) for k, v in primary["multiboot_markers"].items()}
            == {k: bool(v) for k, v in secondary["multiboot_markers"].items()}
        )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print_human_report(primary)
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
