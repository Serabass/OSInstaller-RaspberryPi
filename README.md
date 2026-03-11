# Raspberry Pi Install/Provisioning Appliance

Single-device appliance on Raspberry Pi 4B: local install/provisioning for homelab. Primary target: Proxmox VE (custom ISO with embedded answer.toml), exported to the server as USB mass storage via Pi USB gadget mode.

**Access:** Web UI at `http://<rpi-ip>:80` — settings, prepare ISO, export to server. No mini-KVM (screen/keyboard) in MVP; that is v3.

## Quick start (on Raspberry Pi)

### Вариант A: через Docker (рекомендуется)

Приложение (Python backend + React frontend) собирается одним образом в Docker и поднимается на RPi через docker-compose.

1. **Step 0 — USB gadget:** [docs/usb-gadget.md](docs/usb-gadget.md).
2. **Сборка образа** — на машине с репо (Windows/Linux) или прямо на RPi:
   ```powershell
   docker compose -f docker-compose.raspberry.yml build
   ```
   Или через Buildx Bake (одна команда — сборка и пуш в registry):
   ```powershell
   docker buildx bake -f docker-bake.hcl --push
   ```
   Образ будет помечен как `reg.home.local/install-appliance:latest`.
3. **Вариант с registry:** на машине сборки после build:
   ```powershell
   docker push reg.home.local/install-appliance:latest
   ```
   На RPi в `/etc/docker/daemon.json` добавь: `"insecure-registries": ["reg.home.local"]`, затем `sudo systemctl restart docker`.
4. **Запуск на Raspberry:** в каталоге проекта (есть копия репо или только `docker-compose.raspberry.yml` + образ в registry):
   ```bash
   docker compose -f docker-compose.raspberry.yml up -d
   ```
   Если образа нет в registry — собери на RPi: `docker compose -f docker-compose.raspberry.yml up -d --build`.
   UI: `http://<rpi-ip>:80`.

5. **Через Docker Hub (публичный образ):** сборка через bake, на малине — pull из Hub.
   - На ПК (после `docker login`):  
     `docker buildx bake -f docker-bake.hcl dockerhub-rpi --set DOCKERHUB_USER=<логин> --push`
   - На hub.docker.com сделать репо `install-appliance` публичным.
   - На RPi:  
     `DOCKERHUB_USER=<логин> docker compose -f docker-compose.raspberry.hub.yml up -d`

### Вариант B: без Docker

1. **Step 0 — USB gadget:** Follow [docs/usb-gadget.md](docs/usb-gadget.md) to enable USB Mass Storage with a backing file. Connect Pi to PC via USB-C data cable; PC should see a new removable disk.
2. **Install dependencies (on Pi):**
   ```bash
   cd /path/to/proxmox-autoinstall-raspberry
   pip install -r requirements.txt
   # Or: pip install fastapi uvicorn pydantic pydantic-settings
   ```
3. **Install host scripts (optional, for API export control):**
   ```bash
   sudo cp scripts/gadget-start.sh scripts/gadget-stop.sh /usr/local/bin/
   sudo chmod +x /usr/local/bin/gadget-start.sh /usr/local/bin/gadget-stop.sh
   ```
4. **Run the app:**
   - Native: `PYTHONPATH=src python -m uvicorn install_appliance.main:app --host 0.0.0.0 --port 80` (port 80 may need root on Linux).
   - Or use [systemd](systemd/install-appliance.service) and [docs/deployment.md](docs/deployment.md).
5. **Prepare Proxmox ISO:** Use profiles from `config/` (or from [proxmox-autoinstall-win](E:\.dev\.vibecoding\proxmox-autoinstall-win)); prepare image via web UI at `http://<rpi-ip>:80` or API; export via gadget.

### Autoinstall (unattended Proxmox install)

The gadget exports one ISO as a USB disk. **For autoinstall, that ISO must already contain the answer file** — the raw Proxmox ISO does not. The official tool `proxmox-auto-install-assistant` (prepare-iso) is amd64-only, so prepare the ISO on a **PC** (Windows with WSL, or Linux):

1. On the PC: install from [Proxmox repo](https://pve.proxmox.com/wiki/Automated_Installation): `apt install proxmox-auto-install-assistant xorriso`.
2. Get the source ISO (e.g. download from download.proxmox.com) and your `answer.toml` (generate it in the RPi UI and copy the text, or use a profile from `config/`).
3. Run: `./scripts/prepare-iso.sh /path/to/proxmox-ve_9.1-1.iso /path/to/answer.toml /path/to/output_dir` — this creates `output_dir/proxmox-ve_9.1-1-autoinstall.iso`.
4. Copy the `*-autoinstall.iso` to the RPi (e.g. `scp ... a@<rpi-ip>:/var/lib/install-appliance/isos/` or place it in the isos folder that is mounted into the app).
5. In the RPi UI: select that **autoinstall** ISO in Export → Start gadget. Connect the server to the Pi via USB-C and boot from the USB disk — Proxmox will install unattended.

## Repo layout

- `docs/` — architecture, USB gadget steps, data schemas, deployment
- `src/` — backend (FastAPI), catalog, download, generators (Proxmox), export, storage, ui
- `config/` — example answer.toml and profiles
- `systemd/` — host-layer units (gadget, optional storage/kiosk)
- `scripts/` — manual gadget/image scripts
- `tests/` — unit, integration, hardware

## Requirements

- Raspberry Pi 4B, Raspberry Pi OS 64-bit
- Ethernet for network (power Pi separately; USB-C is for gadget only)
- USB-C data cable to connect Pi to target server/PC
- Python 3.9+ and `pip install -r requirements.txt` for the app

## Development and tests

```powershell
# Windows (PowerShell)
cd proxmox-autoinstall-raspberry
pip install -r requirements.txt
$env:PYTHONPATH = "src"
pytest tests/unit -v
```

On Linux/RPi:
```bash
pip install -r requirements.txt
PYTHONPATH=src pytest tests/unit -v
```
