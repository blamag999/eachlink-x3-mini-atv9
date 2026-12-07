#!/usr/bin/env bash
# ==============================================================================
# optimize_rom.sh — Tự động tối ưu ROM ATV9 cho Eachlink X3 Mini (S905X3)
# ROM nền: X3MINI_ATV9_4GB_RTL8821CS_TEST.img (Android 9 API 28, Treble, 32-bit)
#
# Quy trình:
#   1. (Tùy chọn) Build CleanYourTV v3.6 APK từ blamag999/cleanyourtv (custom/launcher-v3.6)
#   2. ampack unpack <input.img>
#   3. simg2img chuyển system/vendor/product.PARTITION sang ext4 thô
#   4. Debloat qua debugfs theo config/debloat.list (bao gồm gỡ launcher gốc)
#   5. Cài đặt CleanYourTV v3.6 vào /system/priv-app/CleanYourTV/CleanYourTV.apk (mặc định)
#      và chép keylayout Bluetooth remote Mi Box S 4K 3rd Gen vào vendor:/usr/keylayout/
#   6. Patch build.prop (system & vendor) qua debugfs theo config/*.patch
#   7. Kiểm tra toàn vẹn ext4 bằng e2fsck -fy -> img2simg -> ampack pack --verify
#
# Yêu cầu công cụ: ampack, simg2img, img2simg, debugfs, e2fsck
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_DIR="${REPO_ROOT}/config"
OVERLAY_DIR="${REPO_ROOT}/overlay"

INPUT_IMG=""
OUTPUT_IMG=""
WORK_DIR=""
LAUNCHER_APK=""
BUILD_LAUNCHER=0
DRY_RUN=0
KEEP_WORK=0

usage() {
  cat <<EOF
Cách dùng:
  $(basename "$0") -i <input.img> -o <output.img> [--build-launcher | --launcher-apk <apk>] [tùy chọn]

Tùy chọn:
  -i, --input <img_file>    File ROM gốc (.img) (ví dụ: X3MINI_ATV9_4GB_RTL8821CS_TEST.img)
  -o, --output <img_file>   File ROM đầu ra (.img) sau khi tối ưu
  -w, --work-dir <dir>      Thư mục làm việc tạm (mặc định: tạo tự động trong /tmp)
  --launcher-apk <path>     Đường dẫn CleanYourTV.apk dựng sẵn để cài làm launcher mặc định
  --build-launcher          Tự động chạy scripts/build_cleanyourtv.sh (nhánh custom/launcher-v3.6)
  --config-dir <dir>        Thư mục chứa debloat.list & *.patch (mặc định: ${CONFIG_DIR})
  --overlay-dir <dir>       Thư mục overlay keylayout (mặc định: ${OVERLAY_DIR})
  --dry-run                 Chỉ kiểm tra cấu hình & danh sách thao tác, KHÔNG build .img
  --keep-work               Giữ lại thư mục tạm sau khi hoàn tất
  -h, --help                Hiển thị hướng dẫn
EOF
}

log_info() { printf '[INFO] %s\n' "$*"; }
log_warn() { printf '[WARN] %s\n' "$*" >&2; }
log_ok()   { printf '[ OK ] %s\n' "$*"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    -i|--input)       INPUT_IMG="$2"; shift 2 ;;
    -o|--output)      OUTPUT_IMG="$2"; shift 2 ;;
    -w|--work-dir)    WORK_DIR="$2"; shift 2 ;;
    --launcher-apk)   LAUNCHER_APK="$2"; shift 2 ;;
    --build-launcher) BUILD_LAUNCHER=1; shift ;;
    --config-dir)     CONFIG_DIR="$2"; shift 2 ;;
    --overlay-dir)    OVERLAY_DIR="$2"; shift 2 ;;
    --dry-run)        DRY_RUN=1; shift ;;
    --keep-work)      KEEP_WORK=1; shift ;;
    -h|--help)        usage; exit 0 ;;
    *)
      log_warn "Tham số không hợp lệ: $1"
      usage
      exit 1
      ;;
  esac
done

check_deps() {
  local missing=0
  for cmd in ampack simg2img img2simg debugfs e2fsck; do
    if ! command -v "${cmd}" >/dev/null 2>&1; then
      log_warn "Thiếu công cụ bắt buộc: ${cmd}"
      missing=1
    fi
  done
  if [[ "${missing}" -ne 0 ]]; then
    log_warn "Vui lòng cài đặt: ampack (7Ji/ampack), android-sdk-libsparse-utils, e2fsprogs."
    return 1
  fi
}

# Áp dụng file *.patch (cú pháp SET:key=val và DEL:key) lên 1 file build.prop cục bộ
apply_prop_patch_file() {
  local prop_file="$1"
  local patch_file="$2"
  local tmp_file
  tmp_file="$(mktemp)"
  cp -a "${prop_file}" "${tmp_file}"

  while IFS= read -r raw_line || [[ -n "${raw_line}" ]]; do
    local line="${raw_line%%#*}"
    line="$(printf '%s' "${line}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    [[ -z "${line}" ]] && continue

    if [[ "${line}" == DEL:* ]]; then
      local del_key="${line#DEL:}"
      awk -v k="${del_key}" 'index($0, k "=") != 1 { print }' "${tmp_file}" > "${tmp_file}.next"
      mv "${tmp_file}.next" "${tmp_file}"
      log_ok "  DEL ${del_key}"
    elif [[ "${line}" == SET:* ]]; then
      local kv="${line#SET:}"
      local key="${kv%%=*}"
      local val="${kv#*=}"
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
      log_ok "  SET ${key}=${val}"
    fi
  done < "${patch_file}"

  cat "${tmp_file}" > "${prop_file}"
  rm -f "${tmp_file}"
}

# Xóa đệ quy file hoặc thư mục trong ext4 image bằng debugfs (không cần root/mount)
debugfs_rm_rf() {
  local ext4_img="$1"
  local target_path="$2"

  if ! debugfs -R "stat ${target_path}" "${ext4_img}" >/dev/null 2>&1; then
    log_info "  Không tồn tại (bỏ qua): ${target_path}"
    return 0
  fi

  local stat_out
  stat_out="$(debugfs -R "stat ${target_path}" "${ext4_img}" 2>/dev/null || true)"
  if printf '%s\n' "${stat_out}" | grep -q "Type: directory"; then
    local entries
    entries="$(debugfs -R "ls -p ${target_path}" "${ext4_img}" 2>/dev/null | awk -F/ 'NF>=7 && $6!="." && $6!=".." && $6!="" {print $6}')"
    while IFS= read -r child; do
      [[ -z "${child}" ]] && continue
      debugfs_rm_rf "${ext4_img}" "${target_path}/${child}"
    done <<< "${entries}"
    debugfs -w -R "rmdir ${target_path}" "${ext4_img}" >/dev/null 2>&1 || true
    log_ok "  Đã xóa thư mục: ${target_path}"
  else
    debugfs -w -R "rm ${target_path}" "${ext4_img}" >/dev/null 2>&1 || true
    log_ok "  Đã xóa tệp: ${target_path}"
  fi
}

# Tạo thư mục nếu chưa tồn tại trong ext4 image
debugfs_mkdir_p() {
  local ext4_img="$1"
  local dir_path="$2"
  local current=""
  IFS='/' read -ra segs <<< "${dir_path#/}"
  for seg in "${segs[@]}"; do
    [[ -z "${seg}" ]] && continue
    current="${current}/${seg}"
    if ! debugfs -R "stat ${current}" "${ext4_img}" >/dev/null 2>&1; then
      debugfs -w -R "mkdir ${current}" "${ext4_img}" >/dev/null
      debugfs -w -R "set_inode_field ${current} mode 040755" "${ext4_img}" >/dev/null 2>&1 || true
      debugfs -w -R "set_inode_field ${current} uid 0" "${ext4_img}" >/dev/null 2>&1 || true
      debugfs -w -R "set_inode_field ${current} gid 0" "${ext4_img}" >/dev/null 2>&1 || true
    fi
  done
}

# Ghi đè 1 tệp trong ext4 image bằng debugfs
debugfs_replace_file() {
  local ext4_img="$1"
  local remote_path="$2"
  local local_file="$3"

  debugfs -w -R "rm ${remote_path}" "${ext4_img}" >/dev/null 2>&1 || true
  debugfs -w -R "write ${local_file} ${remote_path}" "${ext4_img}" >/dev/null
  debugfs -w -R "set_inode_field ${remote_path} mode 0100644" "${ext4_img}" >/dev/null 2>&1 || true
  debugfs -w -R "set_inode_field ${remote_path} uid 0" "${ext4_img}" >/dev/null 2>&1 || true
  debugfs -w -R "set_inode_field ${remote_path} gid 0" "${ext4_img}" >/dev/null 2>&1 || true
}

run_debloat_on_partition() {
  local part_name="$1"
  local ext4_img="$2"
  local debloat_file="${CONFIG_DIR}/debloat.list"

  log_info "Debloat phân vùng ${part_name}..."
  while IFS= read -r raw_line || [[ -n "${raw_line}" ]]; do
    local line="${raw_line%%#*}"
    line="$(printf '%s' "${line}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    [[ -z "${line}" ]] && continue
    local p="${line%%:*}"
    local target="${line#*:}"
    [[ "${p}" != "${part_name}" ]] && continue
    debugfs_rm_rf "${ext4_img}" "${target}"
  done < "${debloat_file}"
}

install_vendor_keylayouts() {
  local vendor_ext4="$1"
  local kl_dir="${OVERLAY_DIR}/vendor/usr/keylayout"
  [[ ! -d "${kl_dir}" ]] && return 0

  log_info "Chép keylayout remote Bluetooth Xiaomi Mi Box S 4K 3rd Gen -> vendor:/usr/keylayout/"
  debugfs_mkdir_p "${vendor_ext4}" "/usr/keylayout"
  for kl_file in "${kl_dir}"/*.kl; do
    [[ ! -f "${kl_file}" ]] && continue
    local base
    base="$(basename "${kl_file}")"
    debugfs_replace_file "${vendor_ext4}" "/usr/keylayout/${base}" "${kl_file}"
    log_ok "  Đã cài keylayout: /usr/keylayout/${base}"
  done
}

install_cleanyourtv_launcher() {
  local system_ext4="$1"
  local apk_path="$2"

  if [[ -z "${apk_path}" || ! -f "${apk_path}" ]]; then
    log_warn "Không có CleanYourTV.apk (bỏ qua cài launcher; truyền --build-launcher hoặc --launcher-apk <path>)."
    return 0
  fi

  log_info "Cài CleanYourTV v3.6 làm launcher mặc định -> system:/system/priv-app/CleanYourTV/CleanYourTV.apk"
  debugfs_mkdir_p "${system_ext4}" "/system/priv-app/CleanYourTV"
  debugfs_replace_file "${system_ext4}" "/system/priv-app/CleanYourTV/CleanYourTV.apk" "${apk_path}"
  log_ok "  Đã tích hợp CleanYourTV.apk (com.gathin.tvhome)"
}

main() {
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    log_info "=== DRY-RUN: Kiểm tra cấu hình tối ưu Eachlink X3 Mini ATV9 ==="
    log_info "Debloat list (${CONFIG_DIR}/debloat.list):"
    grep -v '^[[:space:]]*#' "${CONFIG_DIR}/debloat.list" | sed '/^[[:space:]]*$/d; s/^/  - /'
    log_info "System build.prop patch (${CONFIG_DIR}/system_build.prop.patch):"
    grep -v '^[[:space:]]*#' "${CONFIG_DIR}/system_build.prop.patch" | sed '/^[[:space:]]*$/d; s/^/  - /'
    log_info "Vendor build.prop patch (${CONFIG_DIR}/vendor_build.prop.patch):"
    grep -v '^[[:space:]]*#' "${CONFIG_DIR}/vendor_build.prop.patch" | sed '/^[[:space:]]*$/d; s/^/  - /'
    log_info "Bluetooth Remote keylayouts (${OVERLAY_DIR}/vendor/usr/keylayout):"
    for kl in "${OVERLAY_DIR}/vendor/usr/keylayout"/*.kl; do
      [[ -f "${kl}" ]] && printf '  - %s\n' "$(basename "${kl}")"
    done
    log_info "Default Launcher: CleanYourTV v3.6 (https://github.com/blamag999/cleanyourtv @ custom/launcher-v3.6)"
    log_ok "Dry-run hoàn tất (chưa build .img)."
    exit 0
  fi

  if [[ -z "${INPUT_IMG}" || -z "${OUTPUT_IMG}" ]]; then
    log_warn "Cần chỉ định --input và --output (hoặc dùng --dry-run)."
    usage
    exit 1
  fi
  if [[ ! -f "${INPUT_IMG}" ]]; then
    log_warn "Không tìm thấy file ROM đầu vào: ${INPUT_IMG}"
    exit 1
  fi

  check_deps

  local auto_work=0
  if [[ -z "${WORK_DIR}" ]]; then
    WORK_DIR="$(mktemp -d /tmp/x3mini_opt.XXXXXX)"
    auto_work=1
  else
    mkdir -p "${WORK_DIR}"
  fi

  cleanup() {
    if [[ "${auto_work}" -eq 1 && "${KEEP_WORK}" -eq 0 ]]; then
      rm -rf "${WORK_DIR}"
    fi
  }
  trap cleanup EXIT

  if [[ "${BUILD_LAUNCHER}" -eq 1 ]]; then
    LAUNCHER_APK="${WORK_DIR}/CleanYourTV.apk"
    "${SCRIPT_DIR}/build_cleanyourtv.sh" -o "${LAUNCHER_APK}"
  fi

  local unpack_dir="${WORK_DIR}/unpacked"
  local raw_dir="${WORK_DIR}/raw"
  mkdir -p "${unpack_dir}" "${raw_dir}"

  log_info "1/6 Unpack ROM bằng ampack: ${INPUT_IMG}"
  ampack unpack "${INPUT_IMG}" "${unpack_dir}"

  for part in system vendor product; do
    local part_file="${unpack_dir}/${part}.PARTITION"
    local raw_file="${raw_dir}/${part}.ext4"
    [[ ! -f "${part_file}" ]] && { log_warn "Không thấy ${part_file}, bỏ qua."; continue; }

    log_info "2/6 Chuyển ${part}.PARTITION -> ext4 thô bằng simg2img"
    simg2img "${part_file}" "${raw_file}"

    log_info "3/6 Áp dụng debloat lên ${part}"
    run_debloat_on_partition "${part}" "${raw_file}"

    if [[ "${part}" == "system" ]]; then
      log_info "4/6 Patch /system/build.prop & tích hợp CleanYourTV v3.6"
      local tmp_prop="${raw_dir}/system_build.prop"
      debugfs -R "dump /system/build.prop ${tmp_prop}" "${raw_file}" >/dev/null
      apply_prop_patch_file "${tmp_prop}" "${CONFIG_DIR}/system_build.prop.patch"
      debugfs_replace_file "${raw_file}" "/system/build.prop" "${tmp_prop}"
      install_cleanyourtv_launcher "${raw_file}" "${LAUNCHER_APK}"
    elif [[ "${part}" == "vendor" ]]; then
      log_info "4/6 Patch /build.prop (vendor) & chép keylayout Bluetooth remote Mi Box S 4K 3rd Gen"
      local tmp_prop="${raw_dir}/vendor_build.prop"
      debugfs -R "dump /build.prop ${tmp_prop}" "${raw_file}" >/dev/null
      apply_prop_patch_file "${tmp_prop}" "${CONFIG_DIR}/vendor_build.prop.patch"
      debugfs_replace_file "${raw_file}" "/build.prop" "${tmp_prop}"
      install_vendor_keylayouts "${raw_file}"
    fi

    log_info "5/6 Kiểm tra ext4 bằng e2fsck và đóng gói sparse bằng img2simg (${part})"
    e2fsck -fy "${raw_file}" || true
    img2simg "${raw_file}" "${part_file}"
  done

  log_info "6/6 Đóng gói ROM đầu ra bằng ampack pack --verify -> ${OUTPUT_IMG}"
  ampack pack --verify "${unpack_dir}" "${OUTPUT_IMG}"
  log_ok "Hoàn tất! File ROM tối ưu: ${OUTPUT_IMG}"
}

main
