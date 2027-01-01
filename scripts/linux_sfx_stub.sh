#!/usr/bin/env bash
set -euo pipefail

APP_NAME="OwlNoManSky"
VERSION="__APP_VERSION_NAME__"
EXPECTED_SHA="__PAYLOAD_SHA256__"
DEST="${HOME}/.local/share/${APP_NAME}"
BIN_DIR="${HOME}/.local/bin"

echo "Installing ${APP_NAME} ${VERSION} to ${DEST}..."
TMP_TGZ="$(mktemp)"
trap 'rm -f "${TMP_TGZ}"' EXIT

MARKER_LINE="$(awk '/^__OWL_NMS_ARCHIVE__$/ {print NR + 1; exit 0}' "$0")"
tail -n "+${MARKER_LINE}" "$0" > "${TMP_TGZ}"

ACTUAL_SHA="$(sha256sum "${TMP_TGZ}" | awk '{print $1}')"
if [[ "${ACTUAL_SHA}" != "${EXPECTED_SHA}" ]]; then
  echo "ERROR: SHA-256 mismatch (expected ${EXPECTED_SHA}, got ${ACTUAL_SHA})" >&2
  exit 1
fi

mkdir -p "${DEST}" "${BIN_DIR}"
tar -xzf "${TMP_TGZ}" -C "${DEST}" --strip-components=1
chmod +x "${DEST}/launch_linux.sh"
ln -sf "${DEST}/launch_linux.sh" "${BIN_DIR}/owlnomanssky"
echo "Done! Launch via ${BIN_DIR}/owlnomanssky or ${DEST}/launch_linux.sh"
exit 0
__OWL_NMS_ARCHIVE__
