#!/bin/bash
# Run on RPi (or via ssh): add WiFi MikroTik-9DA0AC and connect.
# Usage: run on RPi or: ssh a@192.168.88.251 'sudo bash -s' < scripts/setup-wifi-rpi.sh
set -e
CONN="MikroTik-9DA0AC"
SSID="MikroTik-9DA0AC"
PSK="MYZLMGFPT3"

nmcli connection delete "$CONN" 2>/dev/null || true
nmcli connection add type wifi con-name "$CONN" ssid "$SSID" \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PSK" \
  connection.autoconnect yes
if nmcli connection up "$CONN"; then
  echo "Connected to $SSID"
  ip -br addr show wlan0
else
  echo "Profile saved. Will autoconnect when $SSID is in range."
fi
nmcli connection show
