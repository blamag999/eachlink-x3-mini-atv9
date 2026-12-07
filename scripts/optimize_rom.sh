#!/usr/bin/env bash
# ==============================================================================
# optimize_rom.sh — Áp dụng cấu hình tối ưu ATV9 cho Eachlink X3 Mini (S905X3)
# ROM nền: X3MINI_ATV9_4GB_RTL8821CS_TEST.img (Android 9 API 28, Treble, 32-bit)
#
# Lưu ý: Script này thao tác trên các thư mục phân vùng đã mount/unpack
# (system, vendor, product). KHÔNG tự động build hay đóng gói file .img.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_DIR="${REPO_ROOT}/config"

SYSTEM_DIR=""
VENDOR_DIR=""
PRODUCT_DIR=""
ROOT_DIR=""
DRY_RUN=0

usage() {
  cat <<EOF
Cách dùng:
  $(basename "$0") --root <thư_mục_chứa_system_vendor_product> [--dry-run]
  $(basename "$0") --system <dir> --vendor <dir> [--product <dir>] [--dry-run]

Tùy chọn:
  --root <dir>        Thư mục gốc chứa các thư mục con: system/, vendor/, product/
  --system <dir>      Đường dẫn phân vùng system đã mount/unpack
  --vendor <dir>      Đường dẫn phân vùng vendor đã mount/unpack
  --product <dir>     Đường dẫn phân vùng product đã mount/unpack (nếu tách riêng)
  --config-dir <dir>  Thư mục cấu hình (mặc định: ${CONFIG_DIR})
  --dry-run           Chỉ mô phỏng, không sửa đổi hay xóa file thật
  -h, --help          Hiển thị hướng dẫn này
EOF
}

log_info() { printf '[INFO] %s\n' "$*"; }
log_warn() { printf '[WARN] %s\n' "$*" >&2; }
log_ok()   { printf '[ OK ] %s\n' "$*"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --root)       ROOT_DIR="$2"; shift 2 ;;
    --system)     SYSTEM_DIR="$2"; shift 2 ;;
    --vendor)     VENDOR_DIR="$2"; shift 2 ;;
    --product)    PRODUCT_DIR="$2"; shift 2 ;;
    --config-dir) CONFIG_DIR="$2"; shift 2 ;;
    --dry-run)    DRY_RUN=1; shift ;;
    -h|--help)    usage; exit 0 ;;
    *)
      log_warn "Tham số không hợp lệ: $1"
      usage
      exit 1
      ;;
  esac
done

if [[ -n "${ROOT_DIR}" ]]; then
  [[ -z "${SYSTEM_DIR}"  ]] && SYSTEM_DIR="${ROOT_DIR}/system"
  [[ -z "${VENDOR_DIR}"  ]] && VENDOR_DIR="${ROOT_DIR}/vendor"
  [[ -z "${PRODUCT_DIR}" ]] && PRODUCT_DIR="${ROOT_DIR}/product"
fi

if [[ -z "${SYSTEM_DIR}" && -z "${VENDOR_DIR}" && -z "${PRODUCT_DIR}" ]]; then
  log_warn "Cần chỉ định ít nhất --root hoặc --system / --vendor."
  usage
  exit 1
fi

# Tự động nhận diện layout system-as-root (SAR): <system>/system/build.prop
resolve_system_root() {
  local base="$1"
  if [[ -f "${base}/system/build.prop" ]]; then
    printf '%s' "${base}/system"
  else
    printf '%s' "${base}"
  fi
}

# Áp dụng file rule build.prop (hỗ trợ key=value và !key) một cách an toàn, idempotent
apply_prop_rules() {
  local prop_file="$1"
  local rules_file="$2"

  if [[ ! -f "${prop_file}" ]]; then
    log_warn "Không tìm thấy file prop: ${prop_file} (bỏ qua)"
    return 0
  fi

  if [[ ! -f "${rules_file}" ]]; then
    log_warn "Không tìm thấy file cấu hình: ${rules_file} (bỏ qua)"
    return 0
  fi

  log_info "Áp dụng tinh chỉnh $(basename "${rules_file}") -> ${prop_file}"

  if [[ "${DRY_RUN}" -eq 1 ]]; then
    while IFS= read -r raw_line || [[ -n "${raw_line}" ]]; do
      local line="${raw_line%%#*}"
      line="$(printf '%s' "${line}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
      [[ -z "${line}" ]] && continue
      if [[ "${line}" == !* ]]; then
        log_info "  [DRY-RUN] Xóa thuộc tính: ${line#!}"
      else
        log_info "  [DRY-RUN] Đặt thuộc tính: ${line}"
      fi
    done < "${rules_file}"
    return 0
  fi

  local tmp_file
  tmp_file="$(mktemp)"
  cp -a "${prop_file}" "${tmp_file}"

  while IFS= read -r raw_line || [[ -n "${raw_line}" ]]; do
    local line="${raw_line%%#*}"
    line="$(printf '%s' "${line}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    [[ -z "${line}" ]] && continue

    if [[ "${line}" == !* ]]; then
      local del_key="${line#!}"
      awk -v k="${del_key}" 'index($0, k "=") != 1 { print }' "${tmp_file}" > "${tmp_file}.next"
      mv "${tmp_file}.next" "${tmp_file}"
      log_ok "  Đã xóa: ${del_key}"
    elif [[ "${line}" == *=* ]]; then
      local key="${line%%=*}"
      local val="${line#*=}"
      awk -v k="${key}" -v v="${val}" '
        BEGIN { updated = 0 }
        index($0, k "=") == 1 {
          if (!updated) {
            print k "=" v
            updated = 1
          }
          next
        }
        { print }
        END {
          if (!updated) {
            print k "=" v
          }
        }
      ' "${tmp_file}" > "${tmp_file}.next"
      mv "${tmp_file}.next" "${tmp_file}"
      log_ok "  Đã đặt: ${key}=${val}"
    fi
  done < "${rules_file}"

  # Bảo toàn quyền sở hữu & permission gốc của prop_file
  cat "${tmp_file}" > "${prop_file}"
  rm -f "${tmp_file}"
}

remove_target() {
  local target="$1"
  local label="$2"
  if [[ -e "${target}" || -L "${target}" ]]; then
    if [[ "${DRY_RUN}" -eq 1 ]]; then
      log_info "  [DRY-RUN] Sẽ xóa (${label}): ${target}"
    else
      rm -rf "${target}"
      log_ok "  Đã xóa (${label}): ${target}"
    fi
  else
    log_info "  Không tồn tại (bỏ qua): ${target}"
  fi
}

# ==============================================================================
# BƯỚC 1: DEBLOAT
# ==============================================================================
run_debloat() {
  local debloat_file="${CONFIG_DIR}/debloat.list"
  if [[ ! -f "${debloat_file}" ]]; then
    log_warn "Không tìm thấy ${debloat_file}"
    return 1
  fi

  local sys_root=""
  [[ -n "${SYSTEM_DIR}" ]] && sys_root="$(resolve_system_root "${SYSTEM_DIR}")"

  log_info "=== BƯỚC 1: Debloat ứng dụng không cần thiết ==="
  while IFS= read -r raw_line || [[ -n "${raw_line}" ]]; do
    local line="${raw_line%%#*}"
    line="$(printf '%s' "${line}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    [[ -z "${line}" ]] && continue

    local part="${line%%/*}"
    local rel="${line#*/}"
    local target=""

    case "${part}" in
      system)
        [[ -n "${sys_root}" ]] && target="${sys_root}/${rel}"
        ;;
      vendor)
        [[ -n "${VENDOR_DIR}" ]] && target="${VENDOR_DIR}/${rel}"
        ;;
      product)
        if [[ -n "${PRODUCT_DIR}" && -d "${PRODUCT_DIR}" ]]; then
          target="${PRODUCT_DIR}/${rel}"
        elif [[ -n "${sys_root}" && -d "${sys_root}/product" ]]; then
          target="${sys_root}/product/${rel}"
        fi
        ;;
      *)
        log_warn "Phân vùng không hỗ trợ trong debloat.list: ${line}"
        continue
        ;;
    esac

    if [[ -n "${target}" ]]; then
      remove_target "${target}" "debloat"
    else
      log_warn "Chưa cung cấp thư mục cho phân vùng '${part}', bỏ qua: ${line}"
    fi
  done < "${debloat_file}"

  # Kiểm tra các ứng dụng quan trọng phải được giữ lại
  if [[ -n "${sys_root}" ]]; then
    log_info "Kiểm tra các ứng dụng được giữ lại:"
    for app in Tubesky Pumpkin FileBrowser AppDrawer; do
      local found=0
      for sub in app priv-app; do
        if [[ -e "${sys_root}/${sub}/${app}" ]]; then
          log_ok "  Giữ nguyên: ${sys_root}/${sub}/${app}"
          found=1
        fi
      done
      if [[ "${found}" -eq 0 ]]; then
        log_info "  (Chưa thấy ${app} trong system/app hoặc system/priv-app — có thể nằm ở product/preinstall)"
      fi
    done
  fi
}

# ==============================================================================
# BƯỚC 2: TỐI ƯU BOOT TIME (XÓA BOOTVIDEO, GIỮ LOGO X3 TĨNH TỪ U-BOOT)
# ==============================================================================
run_fast_boot() {
  log_info "=== BƯỚC 2: Tối ưu boot time (xóa bootvideo, tắt bootanimation) ==="
  if [[ -n "${VENDOR_DIR}" ]]; then
    remove_target "${VENDOR_DIR}/etc/bootvideo" "bootvideo"
    remove_target "${VENDOR_DIR}/etc/bootvideo.zip" "bootvideo"
  else
    log_warn "Chưa chỉ định --vendor, bỏ qua xóa /vendor/etc/bootvideo*"
  fi
}

# ==============================================================================
# BƯỚC 3: TINH CHỈNH BUILD.PROP
# ==============================================================================
run_build_prop() {
  log_info "=== BƯỚC 3: Tinh chỉnh build.prop ==="
  if [[ -n "${SYSTEM_DIR}" ]]; then
    local sys_root
    sys_root="$(resolve_system_root "${SYSTEM_DIR}")"
    apply_prop_rules "${sys_root}/build.prop" "${CONFIG_DIR}/system_build_prop.conf"
  fi

  if [[ -n "${VENDOR_DIR}" ]]; then
    apply_prop_rules "${VENDOR_DIR}/build.prop" "${CONFIG_DIR}/vendor_build_prop.conf"
    if [[ -f "${VENDOR_DIR}/default.prop" ]]; then
      apply_prop_rules "${VENDOR_DIR}/default.prop" "${CONFIG_DIR}/vendor_build_prop.conf"
    fi
  fi
}

main() {
  log_info "Eachlink X3 Mini ATV9 Optimizer (S905X3 / 4GB DDR3 / RTL8821CS)"
  [[ "${DRY_RUN}" -eq 1 ]] && log_info "Chế độ: DRY-RUN (không thay đổi file thật)"

  run_debloat
  run_fast_boot
  run_build_prop

  log_ok "Hoàn tất áp dụng cấu hình tối ưu ATV9!"
}

main
