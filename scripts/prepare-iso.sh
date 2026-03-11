#!/usr/bin/env bash
# Prepare Proxmox ISO with embedded answer.toml (host-layer script).
# Requires: proxmox-auto-install-assistant and xorriso on the host (Debian + Proxmox repo),
# or run inside a container that has them.
# Usage:
#   ./prepare-iso.sh /path/to/source.iso /path/to/answer.toml /path/to/output_dir
# Output: $output_dir/<basename>-autoinstall.iso
set -euo pipefail

SOURCE_ISO="${1:-}"
ANSWER_FILE="${2:-}"
OUTPUT_DIR="${3:-}"

err() { echo "ERROR: $*" >&2; exit 1; }
info() { echo "[prepare-iso] $*"; }

[[ -n "$SOURCE_ISO" && -f "$SOURCE_ISO" ]] || err "Usage: $0 /path/to/source.iso /path/to/answer.toml /path/to/output_dir"
[[ -n "$ANSWER_FILE" && -f "$ANSWER_FILE" ]] || err "Answer file not found: $ANSWER_FILE"
[[ -n "$OUTPUT_DIR" ]] || err "Output dir required"
mkdir -p "$OUTPUT_DIR"

if command -v proxmox-auto-install-assistant &>/dev/null; then
  info "Validating answer file..."
  proxmox-auto-install-assistant validate-answer "$ANSWER_FILE" || err "Answer validation failed"
  info "Running prepare-iso..."
  OUT_NAME=$(basename "$SOURCE_ISO" .iso)-autoinstall.iso
  proxmox-auto-install-assistant prepare-iso "$SOURCE_ISO" --fetch-from iso --answer-file "$ANSWER_FILE"
  PREPARED=$(dirname "$SOURCE_ISO")/$(basename "$SOURCE_ISO" .iso)-auto-from-iso.iso
  if [[ -f "$PREPARED" ]]; then
    mv "$PREPARED" "$OUTPUT_DIR/$OUT_NAME"
    info "Done: $OUTPUT_DIR/$OUT_NAME"
  else
    err "prepare-iso did not create $PREPARED"
  fi
else
  info "proxmox-auto-install-assistant not found. Use Docker or install from Proxmox repo (see docs/usb-gadget.md and proxmox-autoinstall-win)."
  err "Cannot prepare ISO on this host"
fi
exit 0
