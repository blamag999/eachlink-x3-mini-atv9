#!/usr/bin/env bash
# ==============================================================================
# build_cleanyourtv.sh — Tải và build CleanYourTV Launcher v3.6 APK
# Nguồn: https://github.com/blamag999/cleanyourtv (nhánh: custom/launcher-v3.6)
# Package: com.gathin.tvhome (minSdk 26, thuần Java, tương thích ATV9 32-bit)
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

LAUNCHER_REPO="${LAUNCHER_REPO:-https://github.com/blamag999/cleanyourtv.git}"
LAUNCHER_BRANCH="${LAUNCHER_BRANCH:-custom/launcher-v3.6}"
OUTPUT_APK="${REPO_ROOT}/work/CleanYourTV.apk"
SRC_DIR=""
KEEP_SRC=0
LAUNCHER_COMMIT=""

usage() {
  cat <<EOF
Cách dùng:
  $(basename "$0") [-o <output.apk>] [--branch <branch>] [--repo <url>] [--keep-src]

Tùy chọn:
  -o, --output <path>   Đường dẫn xuất file APK (mặc định: ${OUTPUT_APK})
  --commit <sha>         Commit SHA 40 ký tự đã duyệt (bắt buộc)
  --repo <url>          URL git repo CleanYourTV (mặc định: ${LAUNCHER_REPO})
  --branch <branch>     Nhánh git cần build (mặc định: ${LAUNCHER_BRANCH})
  --src-dir <dir>       Dùng thư mục mã nguồn đã clone sẵn
  --keep-src            Giữ lại thư mục clone tạm sau khi build
  -h, --help            Hiển thị hướng dẫn
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -o|--output) OUTPUT_APK="$2"; shift 2 ;;
    --commit)    LAUNCHER_COMMIT="$2"; shift 2 ;;
    --repo)      LAUNCHER_REPO="$2"; shift 2 ;;
    --branch)    LAUNCHER_BRANCH="$2"; shift 2 ;;
    --src-dir)   SRC_DIR="$2"; shift 2 ;;
    --keep-src)  KEEP_SRC=1; shift ;;
    -h|--help)   usage; exit 0 ;;
    *)
      printf '[WARN] Tham số không hợp lệ: %s\n' "$1" >&2
      usage
      exit 1
      ;;
  esac
done

if [[ ! "${LAUNCHER_COMMIT}" =~ ^[0-9a-f]{40}$ ]]; then
  printf "[ERROR] Require approved --commit SHA\n" >&2; exit 1
fi
AUTO_CLONE=0
if [[ -z "${SRC_DIR}" ]]; then
  SRC_DIR="$(mktemp -d /tmp/cleanyourtv_build.XXXXXX)"
  AUTO_CLONE=1
fi

cleanup() {
  if [[ "${AUTO_CLONE}" -eq 1 && "${KEEP_SRC}" -eq 0 ]]; then
    rm -rf "${SRC_DIR}"
  fi
}
trap cleanup EXIT

if [[ "${AUTO_CLONE}" -eq 1 ]]; then
  printf '[INFO] Clone %s (nhánh %s)...\n' "${LAUNCHER_REPO}" "${LAUNCHER_BRANCH}"
  git -C "${SRC_DIR}" init -q
  git -C "${SRC_DIR}" remote add origin "${LAUNCHER_REPO}"
  git -C "${SRC_DIR}" fetch --depth 1 origin "${LAUNCHER_COMMIT}"
  git -C "${SRC_DIR}" checkout --detach FETCH_HEAD
fi

if [[ "$(git -C "${SRC_DIR}" rev-parse HEAD)" != "${LAUNCHER_COMMIT}" || -n "$(git -C "${SRC_DIR}" status --porcelain)" ]]; then
  printf "[ERROR] Wrong source SHA or dirty checkout\n" >&2; exit 1
fi
if [[ ! -f "${SRC_DIR}/launcher/gradlew" ]]; then
  printf '[ERROR] Không tìm thấy launcher/gradlew trong %s\n' "${SRC_DIR}" >&2
  exit 1
fi

printf '[INFO] Build CleanYourTV release APK (Gradle)...\n'
(
  cd "${SRC_DIR}/launcher"
  chmod +x ./gradlew
  ./gradlew :app:assembleRelease --no-daemon
)

BUILT_APK="${SRC_DIR}/launcher/app/build/outputs/apk/release/app-release.apk"
if [[ ! -f "${BUILT_APK}" ]]; then
  BUILT_APK="$(find "${SRC_DIR}/launcher/app/build/outputs/apk/release" -maxdepth 1 -name '*.apk' | head -n 1 || true)"
fi

if [[ -z "${BUILT_APK}" || ! -f "${BUILT_APK}" ]]; then
  printf '[ERROR] Không tìm thấy APK đầu ra sau khi build.\n' >&2
  exit 1
fi

mkdir -p "$(dirname "${OUTPUT_APK}")"
command -v apksigner >/dev/null
apksigner verify --min-sdk-version 28 --print-certs "${BUILT_APK}"
if [[ -e "${OUTPUT_APK}" ]]; then printf "[ERROR] Output already exists\n" >&2; exit 1; fi
cp "${BUILT_APK}" "${OUTPUT_APK}"
sha256sum "${OUTPUT_APK}"
printf "[INFO] Source commit: %s\n" "${LAUNCHER_COMMIT}"
printf '[ OK ] Đã build CleanYourTV v3.6 APK -> %s (%s)\n' "${OUTPUT_APK}" "$(du -h "${OUTPUT_APK}" | awk '{print $1}')"
