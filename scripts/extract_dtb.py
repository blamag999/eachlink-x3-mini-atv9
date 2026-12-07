#!/usr/bin/env python3
"""
extract_dtb.py — Trích xuất và kiểm tra DTB từ phân vùng _aml_dtb.PARTITION / dtb.img / ROM Amlogic.

Chức năng:
  - Hỗ trợ cả DTB thô (magic 0xD00DFEED), multi-DTB (AML_DTB), và DTB nén gzip.
  - Nhận diện `amlogic-dt-id` (ví dụ: sm1_ac213_4g), `model`, `compatible`.
  - Tùy chọn dịch ngược sang .dts bằng `dtc` (nếu hệ thống có cài `device-tree-compiler`)
    và kiểm tra trạng thái node `sd@ffe05000` (status = "okay").
"""

from __future__ import annotations

import argparse
import gzip
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

FDT_MAGIC = b"\xd0\x0d\xfe\xed"
GZIP_MAGIC = b"\x1f\x8b\x08"
DEFAULT_TARGET_DTB_ID = "sm1_ac213_4g"


def parse_fdt_header(buf: bytes, offset: int) -> tuple[int, int] | None:
    """Đọc (totalsize, version) từ FDT header 40 byte tại offset."""
    if offset + 40 > len(buf):
        return None
    magic, totalsize, off_dt_struct, off_dt_strings, off_mem_rsvmap, version = struct.unpack_from(
        ">IIIIII", buf, offset
    )
    if magic != 0xD00DFEED:
        return None
    if totalsize < 40 or offset + totalsize > len(buf):
        return None
    if not (off_dt_struct < totalsize and off_dt_strings < totalsize and off_mem_rsvmap < totalsize):
        return None
    if version < 16 or version > 20:
        return None
    return totalsize, version


def extract_ascii_tag(dtb: bytes, prop_pattern: bytes) -> str | None:
    """Tìm nhanh chuỗi ASCII liên quan (vd: sm1_ac213_4g) trong blob DTB."""
    m = re.search(prop_pattern, dtb)
    if not m:
        return None
    return m.group(0).decode("ascii", errors="ignore")


def detect_amlogic_dt_id(dtb: bytes) -> str:
    # Các DTB Amlogic S905X3 (SM1) thường có ID dạng sm1_ac213_4g, g12a_..., g12b_...
    match = re.search(rb"(?:sm1|g12a|g12b|gxl|gxm)_[a-z0-9_]{3,32}", dtb)
    if match:
        return match.group(0).decode("ascii", errors="ignore")
    return "unknown"


def scan_dtbs_in_buffer(buf: bytes, source_label: str) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    cursor = 0
    while True:
        idx = buf.find(FDT_MAGIC, cursor)
        if idx == -1:
            break
        hdr = parse_fdt_header(buf, idx)
        if hdr is None:
            cursor = idx + 4
            continue
        totalsize, version = hdr
        blob = buf[idx : idx + totalsize]
        dt_id = detect_amlogic_dt_id(blob)
        found.append(
            {
                "source": source_label,
                "offset": idx,
                "size": totalsize,
                "version": version,
                "dt_id": dt_id,
                "blob": blob,
            }
        )
        cursor = idx + totalsize
    return found


def collect_all_dtbs(data: bytes) -> list[dict[str, object]]:
    results = scan_dtbs_in_buffer(data, "raw")

    # Kiểm tra thêm các khối gzip (phổ biến trong _aml_dtb.PARTITION)
    pos = 0
    while True:
        idx = data.find(GZIP_MAGIC, pos)
        if idx == -1:
            break
        try:
            decompressed = gzip.decompress(data[idx:])
            results.extend(scan_dtbs_in_buffer(decompressed, f"gzip@0x{idx:x}"))
        except Exception:
            pass
        pos = idx + 1

    return results


def check_sd_node_in_dts(dts_text: str) -> str:
    match = re.search(r"sd@ffe05000\s*\{([^}]*)\}", dts_text, flags=re.DOTALL)
    if not match:
        return "not_found"
    body = match.group(1)
    status_match = re.search(r'status\s*=\s*"([^"]+)"', body)
    return status_match.group(1) if status_match else "unspecified"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Trích xuất và xác minh DTB (mặc định kiểm tra sm1_ac213_4g) từ file Amlogic."
    )
    parser.add_argument("input", type=Path, help="Đường dẫn tới _aml_dtb.PARTITION, dtb.img hoặc file .img")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Thư mục lưu các file .dtb trích xuất")
    parser.add_argument(
        "--filter",
        type=str,
        default=None,
        help="Chỉ xuất các DTB có dt_id khớp chuỗi này (ví dụ: sm1_ac213_4g)",
    )
    parser.add_argument(
        "--decompile",
        action="store_true",
        help="Dịch ngược sang .dts bằng dtc (nếu có) và kiểm tra sd@ffe05000",
    )
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"[ERROR] Không tìm thấy file: {args.input}", file=sys.stderr)
        return 1

    data = args.input.read_bytes()
    dtbs = collect_all_dtbs(data)

    if not dtbs:
        print("[WARN] Không tìm thấy blob FDT (0xD00DFEED) nào trong file đầu vào.")
        return 2

    dtc_bin = shutil.which("dtc") if args.decompile else None
    if args.decompile and not dtc_bin:
        print("[WARN] Không tìm thấy lệnh `dtc` (cài gói `device-tree-compiler` để dịch ngược .dts).", file=sys.stderr)

    if args.output is not None:
        args.output.mkdir(parents=True, exist_ok=True)

    print(f"Tìm thấy {len(dtbs)} DTB trong {args.input}:")
    matched_count = 0

    for i, item in enumerate(dtbs):
        dt_id = str(item["dt_id"])
        if args.filter and args.filter not in dt_id:
            continue
        matched_count += 1
        star = " [TARGET VERIFIED]" if dt_id == DEFAULT_TARGET_DTB_ID else ""
        print(
            f"  [{i:02d}] id={dt_id:<20} size={item['size']} bytes "
            f"ver={item['version']} src={item['source']}@0x{item['offset']:x}{star}"
        )

        blob = item["blob"]
        assert isinstance(blob, bytes)

        dtb_out_path: Path | None = None
        if args.output is not None:
            safe_name = f"{i:02d}_{dt_id}.dtb"
            dtb_out_path = args.output / safe_name
            dtb_out_path.write_bytes(blob)
            print(f"       -> Đã lưu: {dtb_out_path}")

        if dtc_bin:
            proc = subprocess.run(
                [dtc_bin, "-I", "dtb", "-O", "dts", "-q"],
                input=blob,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            if proc.returncode == 0:
                dts_text = proc.stdout.decode("utf-8", errors="replace")
                sd_status = check_sd_node_in_dts(dts_text)
                print(f"       -> sd@ffe05000 status: {sd_status}")
                if dtb_out_path is not None:
                    dts_path = dtb_out_path.with_suffix(".dts")
                    dts_path.write_text(dts_text, encoding="utf-8")
                    print(f"       -> Đã dịch ngược: {dts_path}")
            else:
                print(f"       -> [WARN] dtc lỗi: {proc.stderr.decode('utf-8', errors='replace').strip()}")

    if args.filter and matched_count == 0:
        print(f"[WARN] Không có DTB nào khớp bộ lọc '{args.filter}'.")
        return 3

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
