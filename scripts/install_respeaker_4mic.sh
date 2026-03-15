#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  exec sudo "$0" "$@"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PATCH_FILE="${REPO_ROOT}/patches/hintak-respeaker-rpi4.patch"
UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/HinTak/seeed-voicecard.git}"
UPSTREAM_COMMIT="${UPSTREAM_COMMIT:-1a07cfa0e17d27b29a9af0c40a3bfb0d364d8c48}"
BUILD_ROOT="${REPO_ROOT}/.build"
SOURCE_DIR="${BUILD_ROOT}/seeed-voicecard-hintak"
OVERLAYS_DIR="/boot/firmware/overlays"
CONFIG_TXT="/boot/firmware/config.txt"
MODULE_DIR="/lib/modules/$(uname -r)/updates/respeaker"

if [[ ! -d "${OVERLAYS_DIR}" ]]; then
  OVERLAYS_DIR="/boot/overlays"
  CONFIG_TXT="/boot/config.txt"
fi

apt-get update
apt-get install -y \
  alsa-utils \
  build-essential \
  device-tree-compiler \
  dkms \
  git \
  i2c-tools \
  raspberrypi-kernel-headers \
  xz-utils

mkdir -p "${BUILD_ROOT}"

if [[ ! -d "${SOURCE_DIR}/.git" ]]; then
  git clone "${UPSTREAM_URL}" "${SOURCE_DIR}"
fi

git -C "${SOURCE_DIR}" fetch --all --tags
git -C "${SOURCE_DIR}" checkout "${UPSTREAM_COMMIT}"

if git -C "${SOURCE_DIR}" apply --reverse --check "${PATCH_FILE}" >/dev/null 2>&1; then
  echo "Patch already applied"
else
  git -C "${SOURCE_DIR}" apply "${PATCH_FILE}"
fi

(
  cd "${SOURCE_DIR}"
  ./builddtbo.sh
  make -j"$(nproc)"
)

mkdir -p /etc/voicecard
install -m 0644 "${SOURCE_DIR}/asound_4mic.conf" /etc/voicecard/asound_4mic.conf
install -m 0644 "${SOURCE_DIR}/ac108_asound.state" /etc/voicecard/ac108_asound.state
install -m 0644 "${SOURCE_DIR}/seeed-4mic-voicecard.dtbo" "${OVERLAYS_DIR}/seeed-4mic-voicecard.dtbo"
install -m 0755 "${SOURCE_DIR}/seeed-voicecard" /usr/bin/seeed-voicecard
install -m 0644 "${SOURCE_DIR}/seeed-voicecard.service" /etc/systemd/system/seeed-voicecard.service

mkdir -p "${MODULE_DIR}"
install -m 0644 "${SOURCE_DIR}/snd-soc-ac108.ko" "${MODULE_DIR}/snd-soc-ac108.ko"
install -m 0644 "${SOURCE_DIR}/snd-soc-seeed-voicecard.ko" "${MODULE_DIR}/snd-soc-seeed-voicecard.ko"
depmod -a

if grep -q '^dtparam=audio=on' "${CONFIG_TXT}"; then
  sed -i 's/^dtparam=audio=on$/dtparam=audio=off/' "${CONFIG_TXT}"
elif ! grep -q '^dtparam=audio=off' "${CONFIG_TXT}"; then
  printf '\ndtparam=audio=off\n' >> "${CONFIG_TXT}"
fi

if ! grep -q '^dtparam=i2s=on' "${CONFIG_TXT}"; then
  printf 'dtparam=i2s=on\n' >> "${CONFIG_TXT}"
fi

if ! grep -q '^dtoverlay=seeed-4mic-voicecard' "${CONFIG_TXT}"; then
  printf 'dtoverlay=seeed-4mic-voicecard\n' >> "${CONFIG_TXT}"
fi

systemctl daemon-reload
systemctl enable seeed-voicecard.service

echo
echo "Install complete."
echo "Next steps:"
echo "  1. Reboot"
echo "  2. Run: arecord -l"
echo "  3. Run: arecord -D hw:seeed4micvoicec -f S32_LE -c 4 -r 16000 -d 3 /tmp/respeaker_test.wav"
