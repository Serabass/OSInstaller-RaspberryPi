#!/usr/bin/env bash
# Run on Raspberry Pi (e.g. via SSH) to check if USB gadget mode can work and if it is currently active.
# Usage: bash scripts/check-gadget-rpi.sh   or   ssh a@192.168.88.251 'bash -s' < scripts/check-gadget-rpi.sh

set -euo pipefail

CONFIGFS="/sys/kernel/config/usb_gadget"
UDC_CLASS="/sys/class/udc"
GADGET_NAME="${GADGET_NAME:-g1}"

echo "=== USB Gadget check on Raspberry Pi ==="
echo ""

# 1. Boot config (dtoverlay dwc2)
echo "[1] Boot config (dtoverlay dwc2)"
for f in /boot/firmware/config.txt /boot/config.txt; do
  if [[ -f "$f" ]]; then
    if grep -q 'dtoverlay=dwc2' "$f" 2>/dev/null; then
      echo "    OK: $f contains dtoverlay=dwc2"
      if grep -q 'dtoverlay=dwc2,dr_mode=host' "$f" 2>/dev/null; then
        echo "    FAIL: dr_mode=host is set - USB-C is host-only, change to dtoverlay=dwc2 or dr_mode=peripheral and reboot"
      fi
    else
      echo "    MISSING: $f has no dtoverlay=dwc2 - add it to [all] section and reboot"
    fi
    break
  fi
done
[[ -f "$f" ]] || echo "    WARN: config.txt not found"

# 2. cmdline (modules-load)
echo ""
echo "[2] Kernel cmdline (modules-load dwc2)"
if [[ -f /proc/cmdline ]]; then
  if grep -q 'modules-load=dwc2' /proc/cmdline 2>/dev/null || grep -q 'dwc2' /proc/cmdline 2>/dev/null; then
    echo "    OK: dwc2 in cmdline"
  else
    echo "    MISSING: add modules-load=dwc2 after rootwait in /boot/firmware/cmdline.txt (or /boot/cmdline.txt) and reboot"
  fi
fi

# 3. configfs
echo ""
echo "[3] configfs (usb_gadget)"
if [[ -d "$CONFIGFS" ]]; then
  echo "    OK: $CONFIGFS exists"
else
  echo "    MISSING: $CONFIGFS - ensure configfs and libcomposite loaded (modules-load=dwc2,libcomposite or just dwc2 on some Pi OS)"
fi

# 4. UDC (USB Device Controller)
echo ""
echo "[4] UDC (USB Device Controller)"
if [[ -d "$UDC_CLASS" ]]; then
  udcs=$(ls "$UDC_CLASS" 2>/dev/null || true)
  if [[ -n "$udcs" ]]; then
    echo "    OK: UDC(s) present: $udcs"
  else
    echo "    MISSING: no UDC - check dtoverlay=dwc2 and that dr_mode is NOT host; reboot"
  fi
else
  echo "    MISSING: $UDC_CLASS"
fi

# 5. Gadget currently active?
echo ""
echo "[5] Gadget currently active?"
if [[ -d "$CONFIGFS/$GADGET_NAME" ]]; then
  if [[ -f "$CONFIGFS/$GADGET_NAME/UDC" ]]; then
    udc_bind=$(cat "$CONFIGFS/$GADGET_NAME/UDC" 2>/dev/null || true)
    if [[ -n "$udc_bind" ]]; then
      echo "    YES: gadget $GADGET_NAME is bound to UDC - server/PC should see the disk (if connected via USB-C)"
      if [[ -f "$CONFIGFS/$GADGET_NAME/functions/mass_storage.usb0/lun.0/file" ]]; then
        backing=$(cat "$CONFIGFS/$GADGET_NAME/functions/mass_storage.usb0/lun.0/file" 2>/dev/null || true)
        echo "    Backing file: $backing"
      fi
    else
      echo "    Gadget dir exists but UDC not bound"
    fi
  else
    echo "    Gadget dir exists, UDC file missing"
  fi
else
  echo "    NO: no gadget started - start from UI (Export -> Start gadget) or: sudo ./scripts/gadget-start.sh /path/to/iso"
fi

# 6. Docker: configfs mount
echo ""
echo "[6] Docker (if app runs in container)"
if [[ -d "/sys/kernel/config" ]] && mountpoint -q /sys/kernel/config 2>/dev/null; then
  echo "    /sys/kernel/config is a mount (e.g. from host)"
fi
if [[ -d "/var/lib/install-appliance/isos" ]]; then
  echo "    OK: host path /var/lib/install-appliance/isos exists"
else
  echo "    WARN: create with: sudo mkdir -p /var/lib/install-appliance/isos /var/lib/install-appliance/export"
fi

# 7. Cable / dmesg hint
echo ""
echo "[7] Recent kernel messages (USB/gadget)"
dmesg 2>/dev/null | grep -iE 'usb|gadget|dwc2|udc|mass.storage' | tail -8 || true

echo ""
echo "=== Summary ==="
echo "If [1]-[4] are OK, gadget mode is ready. Start gadget from UI or gadget-start.sh."
echo "If server still does not see the disk: use USB-C **data** cable (not charge-only), Pi powered separately, connect server to Pi USB-C port."
echo "See docs/usb-gadget.md for details."
