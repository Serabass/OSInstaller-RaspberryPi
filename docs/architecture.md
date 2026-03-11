# Architecture

## Host layer vs App layer

- **Host layer** (always on host, systemd): USB gadget/configfs, backing file switch, storage detection/mount, kiosk bootstrap, hardware init. Does not run inside containers.
- **App layer** (native or in Docker/Podman Compose): Backend API, web UI, ISO/profile catalog, download/checksum, auto-install generators, metadata/cache. Privileged actions (gadget, mount) are done by calling host services (systemd units or sudo scripts), not from inside containers.

## Data flow

1. User opens `http://<rpi-ip>:80` → Web UI.
2. UI calls Backend API: list ISOs, list profiles, create/update profile, prepare image, start/stop export.
3. Prepare image: pick source ISO + profile (answer.toml) → run `proxmox-auto-install-assistant prepare-iso` (or equivalent) → output ISO path.
4. Export: Backend asks host layer to set gadget backing file to the prepared ISO and connect; host runs `gadget-start.sh <path>` (or equivalent systemd service).
5. User connects Pi to server via USB-C; server boots from the “USB stick”. After install, user stops export from UI; host runs `gadget-stop.sh`.

## Storage layout

- `/var/lib/install-appliance/isos/` — source and prepared ISOs.
- `/var/lib/install-appliance/profiles/` — install profiles (YAML/JSON, one file per profile).
- `/var/lib/install-appliance/cache/` — metadata, download cache.
- `/var/lib/install-appliance/export/` — backing file used by gadget (or symlink); host layer reads from here.

Config can point to a preferred volume (e.g. USB SSD); fallback to SD.

## Future (v3+)

- HDMI capture → stream to web UI.
- HID gadget (keyboard + mouse) driven from web UI.
- Both remain in host layer; UI only sends commands/streams.
