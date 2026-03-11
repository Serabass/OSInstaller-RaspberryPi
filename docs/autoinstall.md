# Proxmox autoinstall (unattended install)

To have the server install Proxmox **without prompts**, the USB disk must expose an ISO that **contains the answer file**. The stock Proxmox ISO does not.

## Why no autoinstall with the raw ISO?

The gadget exports one file as the USB disk (e.g. `proxmox-ve_9.1-1.iso`). That ISO is unchanged; the answer.toml you prepare in the UI is only saved on the RPi (e.g. under `/data/export/answer.toml`). The installer on the server reads the answer from **inside** the ISO (or from a labeled partition). So you need an ISO that was built with the answer file **embedded** by `proxmox-auto-install-assistant prepare-iso`.

## Prepare the ISO on a PC

The official tool `proxmox-auto-install-assistant` is **amd64-only**. On the Raspberry Pi (arm64) it is not available from the Proxmox repo. So you prepare the autoinstall ISO on a **PC** (Windows with WSL, or Linux), then copy it to the RPi.

1. **On the PC** (WSL/Debian or Linux):
   - Add Proxmox repo and install:
     ```bash
     echo "deb [arch=amd64] http://download.proxmox.com/debian/pve bookworm pve-no-subscription" | sudo tee /etc/apt/sources.list.d/pve-install-repo.list
     sudo apt update && sudo apt install -y proxmox-auto-install-assistant xorriso
     ```
   - Get the **source** Proxmox ISO (e.g. from [download.proxmox.com](https://download.proxmox.com/iso/)) and your **answer.toml** (generate it in the RPi UI and copy the text, or use a file from `config/`).
   - Run the prepare script from this repo:
     ```bash
     ./scripts/prepare-iso.sh /path/to/proxmox-ve_9.1-1.iso /path/to/answer.toml /path/to/output_dir
     ```
     This creates `output_dir/proxmox-ve_9.1-1-autoinstall.iso`.

2. **Copy the prepared ISO to the RPi:**
   ```bash
   scp /path/to/output_dir/proxmox-ve_9.1-1-autoinstall.iso a@<rpi-ip>:/var/lib/install-appliance/isos/
   ```

3. **On the RPi UI:** In Export, select the **\*-autoinstall.iso** (not the raw one), then **Start gadget**. Connect the server to the Pi via USB-C and boot from the USB disk — Proxmox will install unattended.

## If prepare-iso is available on the host

If you install `proxmox-auto-install-assistant` and `xorriso` on the RPi host (e.g. when/if an arm64 package exists) and set the prepare-iso script path via `INSTALL_APPLIANCE_PREPARE_ISO`, the app can run it: use **Generate answer.toml**, then **Prepare autoinstall ISO** in the UI. If the script is not available, the button returns a message to prepare the ISO on a PC and copy it.

## Answer file via HTTP (no answer in ISO)

Instead of baking the answer into the ISO, the installer can **fetch the answer file from the network**. The appliance serves the current answer at **`/answer.toml`** (GET and POST). The Proxmox installer sends an HTTP POST with JSON (machine info); we respond with the TOML content. So you can use a **single prepared ISO** for all machines and change the answer on the RPi without rebuilding the ISO.

**Steps:**

1. **On the RPi UI:** Set Proxmox params and click **Generate answer.toml** (this saves to `export/answer.toml` and serves it at `/answer.toml`).
2. **Prepare ISO with HTTP fetch** (on a PC with `proxmox-auto-install-assistant`):
   ```bash
   proxmox-auto-install-assistant prepare-iso /path/to/proxmox-ve_9.1-1.iso \
     --fetch-from http \
     --url "http://<rpi-ip>/answer.toml"
   ```
   Replace `<rpi-ip>` with the RPi's IP (e.g. `192.168.88.251`). The server being installed must be able to reach the RPi on the same network (DHCP + same L2).
3. Copy the resulting ISO to the RPi (or use it from the PC). Export it via gadget and boot the server. The installer will POST to `http://<rpi-ip>/answer.toml` and use the returned TOML.

**Notes:**

- If you use **HTTPS** or a **self-signed certificate**, add `--cert-fingerprint "SHA256:xx:xx:..."` (see Proxmox docs).
- The appliance does not use the POST body (MAC/serial) yet; it always returns the same saved answer. For per-machine answers you'd need custom logic or a separate service.

## Prepare ISO via SSH (from the UI)

In the UI, the **Prepare ISO via SSH** card lets you run `proxmox-auto-install-assistant prepare-iso` on another machine (PC or server with the Proxmox repo and the tool installed). You choose:

- **Answer source:** **HTTP** — installer will fetch the answer from this device at `http://<rpi-ip>/answer.toml` (set RPi IP in the form). **Baked** — the current form params are sent as answer.toml and embedded in the ISO on the remote host.
- **SSH:** host, user, password (or key path on the RPi), port. The remote host must have `proxmox-auto-install-assistant` and `xorriso` installed.
- **Remote paths:** full path to the source ISO on the remote machine, and the directory where the prepared ISO should be written (e.g. `/home/admin/out`).

Click **Prepare ISO on remote host**. The app will generate and save the answer (for both modes), then SSH to the host and run the prepare-iso command. The resulting ISO stays on the remote machine; copy it to the RPi or use it from there, then select it in Export and start the gadget.

**Remote host behaviour:**

- **Linux:** The app runs `uname -s` to detect Linux. If `proxmox-auto-install-assistant` is not installed, it adds the Proxmox repo (Debian/Ubuntu), runs `apt-get update` and `apt-get install -y proxmox-auto-install-assistant xorriso`, then runs prepare-iso. The SSH user should have passwordless `sudo` for apt (or you will need to install the tools once by hand).
- **Windows:** The app runs `wsl -e uname -s` to detect WSL. If found, it runs the same repo+install and prepare-iso **inside WSL**. Use **WSL paths** for “Remote source ISO” and “Remote output dir” (e.g. `/home/user/isos/proxmox.iso`, `/home/user/out`, or `/mnt/c/Users/...`). Install WSL if needed: `wsl --install`.
