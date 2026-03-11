#!/usr/bin/env bash
# Start USB Mass Storage gadget via configfs with given backing file.
# Usage: sudo ./gadget-start.sh /path/to/backing.file
# Host must not have the disk mounted when you later run gadget-stop.sh.
set -euo pipefail

BACKING_FILE="${1:-}"
CONFIGFS="${CONFIGFS:-/sys/kernel/config/usb_gadget}"
GADGET_NAME="${GADGET_NAME:-g1}"
ID_VENDOR="${ID_VENDOR:-0x1d6b}"
ID_PRODUCT="${ID_PRODUCT:-0x0104}"
SERIAL="${SERIAL:-fedcba9876543210}"
MANUFACTURER="${MANUFACTURER:-RPi}"
PRODUCT="${PRODUCT:-USB Mass Storage}"

err() { echo "ERROR: $*" >&2; exit 1; }
info() { echo "[gadget-start] $*"; }

[[ -n "$BACKING_FILE" ]] || err "Usage: $0 /path/to/backing.file"
[[ -f "$BACKING_FILE" ]] || err "Backing file not found: $BACKING_FILE"
[[ -d "$CONFIGFS" ]] || err "configfs not found: $CONFIGFS (kernel module configfs and usb_gadget?)"

if [[ -d "$CONFIGFS/$GADGET_NAME" ]]; then
  info "Gadget $GADGET_NAME already exists; stop it first with gadget-stop.sh"
  exit 1
fi

info "Creating gadget $GADGET_NAME with backing file: $BACKING_FILE"
mkdir -p "$CONFIGFS/$GADGET_NAME"
cd "$CONFIGFS/$GADGET_NAME"
echo "$ID_VENDOR"  > idVendor
echo "$ID_PRODUCT" > idProduct
mkdir -p strings/0x409
echo "$SERIAL"     > strings/0x409/serialnumber
echo "$MANUFACTURER" > strings/0x409/manufacturer
echo "$PRODUCT"    > strings/0x409/product

mkdir -p configs/c.1
mkdir -p functions/mass_storage.usb0
echo 1 > functions/mass_storage.usb0/lun.0/removable
echo 0 > functions/mass_storage.usb0/lun.0/ro
echo "$BACKING_FILE" > functions/mass_storage.usb0/lun.0/file
ln -s functions/mass_storage.usb0 configs/c.1/
echo "$(ls /sys/class/udc)" > UDC
info "Gadget started. Connect USB-C to host."
exit 0
