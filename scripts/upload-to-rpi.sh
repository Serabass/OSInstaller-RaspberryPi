#!/bin/bash
# Sync source to RPi. With --build: also build image and restart container.
# Usage: from repo root: ./scripts/upload-to-rpi.sh [--build]
# Run from WSL or Linux. For PowerShell use: .\scripts\upload-to-rpi.ps1 [-Build]

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

RPI="a@192.168.88.251"
PROJ="/home/a/install-appliance-src"
BUILD=false
for arg in "$@"; do
  [ "$arg" = "--build" ] && BUILD=true
done

echo "[upload] RPi: $RPI -> $PROJ"
# Sync same set as upload-to-rpi.ps1
for item in frontend src config scripts; do
  [ -d "$item" ] || continue
  echo "  Copy $item/ ..."
  sshpass -p 'a' scp -o StrictHostKeyChecking=no -r "$item" "$RPI:$PROJ/"
done
for item in requirements.txt pyproject.toml Dockerfile; do
  [ -f "$item" ] || continue
  echo "  Copy $item ..."
  sshpass -p 'a' scp -o StrictHostKeyChecking=no "$item" "$RPI:$PROJ/"
done
[ -f .dockerignore ] && sshpass -p 'a' scp -o StrictHostKeyChecking=no .dockerignore "$RPI:$PROJ/"
echo "[upload] Done."

if [ "$BUILD" = true ]; then
  echo "[build] daemon + build + run on RPi..."
  sshpass -p 'a' scp -o StrictHostKeyChecking=no "$SCRIPT_DIR/rpi-daemon-json.sh" "$RPI:/tmp/"
  sshpass -p 'a' ssh -o StrictHostKeyChecking=no "$RPI" "echo a | sudo -S /tmp/rpi-daemon-json.sh"
  sshpass -p 'a' ssh -o StrictHostKeyChecking=no "$RPI" "echo a | sudo -S docker stop install-appliance 2>/dev/null || true; echo a | sudo -S docker rm install-appliance 2>/dev/null || true"
  sshpass -p 'a' ssh -o StrictHostKeyChecking=no "$RPI" "cd $PROJ && echo a | sudo -S docker build -t reg.home.local/install-appliance:latest ."
  sshpass -p 'a' ssh -o StrictHostKeyChecking=no "$RPI" "echo a | sudo -S docker push reg.home.local/install-appliance:latest" || true
  sshpass -p 'a' ssh -o StrictHostKeyChecking=no "$RPI" "echo a | sudo -S mkdir -p /var/lib/install-appliance/isos /var/lib/install-appliance/export"
  sshpass -p 'a' ssh -o StrictHostKeyChecking=no "$RPI" "echo a | sudo -S docker run -d --name install-appliance --restart unless-stopped -p 80:8080 \
    -e INSTALL_APPLIANCE_DATA=/data -e INSTALL_APPLIANCE_HOST=0.0.0.0 -e INSTALL_APPLIANCE_PORT=8080 \
    -e INSTALL_APPLIANCE_DOWNLOAD_SSL_VERIFY=0 \
    -e INSTALL_APPLIANCE_HOST_DATA_PATH=/var/lib/install-appliance \
    -e INSTALL_APPLIANCE_GADGET_START=/app/scripts/gadget-start.sh -e INSTALL_APPLIANCE_GADGET_STOP=/app/scripts/gadget-stop.sh \
    -v /var/lib/install-appliance:/data -v /var/lib/install-appliance:/var/lib/install-appliance -v /sys/kernel/config:/sys/kernel/config \
    --privileged \
    reg.home.local/install-appliance:latest"
  echo "Done. UI: http://192.168.88.251/"
fi
