#!/usr/bin/env bash
# Stop USB Mass Storage gadget (configfs).
# Unmount/eject the disk on the host before running this.
# Usage: sudo ./gadget-stop.sh
set -euo pipefail

CONFIGFS="${CONFIGFS:-/sys/kernel/config/usb_gadget}"
GADGET_NAME="${GADGET_NAME:-g1}"

err() { echo "ERROR: $*" >&2; exit 1; }
info() { echo "[gadget-stop] $*"; }

[[ -d "$CONFIGFS" ]] || err "configfs not found: $CONFIGFS"

if [[ ! -d "$CONFIGFS/$GADGET_NAME" ]]; then
  info "Gadget $GADGET_NAME not present; nothing to do."
  exit 0
fi

cd "$CONFIGFS/$GADGET_NAME"
if [[ -f UDC ]]; then
  cat UDC > /dev/null 2>/dev/null && echo "" > UDC || true
fi
rm -f configs/c.1/mass_storage.usb0
rmdir configs/c.1 functions/mass_storage.usb0/lun.0 2>/dev/null || true
rmdir functions/mass_storage.usb0 2>/dev/null || true
rmdir configs/c.1 2>/dev/null || true
rmdir strings/0x409 2>/dev/null || true
cd ..
rmdir "$GADGET_NAME" 2>/dev/null || true
info "Gadget stopped."
exit 0
