# USB Mass Storage Gadget on Raspberry Pi 4B (Step 0)

Goal: Raspberry Pi emulates a USB flash drive. One backing file (any ISO or raw image). Connect Pi to PC via USB-C — PC sees a removable disk.

## Which USB port on the Pi?

Use the **USB-C port** (the one used for power). On Pi 4 it is the only port that works in gadget/device mode. The four USB-A ports are host-only and cannot be used for gadget. Connect the server/PC to the Pi’s **USB-C** with a data-capable cable; power the Pi from a separate supply (or PoE).

## Prerequisites

- **Raspberry Pi 4B**, Raspberry Pi OS 64-bit.
- **Power:** Use a separate power supply for the Pi. The USB-C port on Pi 4 in gadget mode is for data only; do not power the Pi through the same USB-C cable used for the PC connection.
- **Network:** Connect Pi via Ethernet (for SSH and updates). Update system: `sudo apt update && sudo apt upgrade -y`.
- **Cable:** Use a **USB-C data cable**. Many USB-C cables are charge-only and do not carry data; if the PC does not see a new disk, try another cable.

## Option A: Fixed backing file at boot (simple)

Backing file path and module are set at boot. To change the file you reboot or switch to Option B.

### 1. Enable dwc2 and prepare backing file

**config.txt** (on Pi: `/boot/firmware/config.txt` or `/boot/config.txt`):

Add at the end:

```
dtoverlay=dwc2
```

**Important:** For gadget (device) mode the USB-C must be in **peripheral** mode. If you have `dtoverlay=dwc2,dr_mode=host`, change it to `dtoverlay=dwc2` or `dtoverlay=dwc2,dr_mode=peripheral`. With `dr_mode=host` the port stays as host only and no UDC will appear. On **Pi 4 Model B** put `dtoverlay=dwc2` in the **`[all]`** section of config.txt (not only under `[cm5]`), otherwise the overlay does not apply. In **cmdline.txt** add after `rootwait`: `modules-load=dwc2,libcomposite` so that configfs gets the `usb_gadget` directory and the DWC2 controller registers as a UDC. Reboot after changing config and cmdline.

**Create a test backing file** (e.g. 100 MiB):

```bash
sudo mkdir -p /var/lib/install-appliance/export
sudo dd if=/dev/zero of=/var/lib/install-appliance/export/backing.bin bs=1M count=100
sudo chmod 644 /var/lib/install-appliance/export/backing.bin
```

Or use an existing ISO:

```bash
sudo cp /path/to/proxmox-ve_9.1-1.iso /var/lib/install-appliance/export/backing.iso
```

### 2. Load g_mass_storage at boot

**cmdline.txt** (on Pi: `/boot/firmware/cmdline.txt` or `/boot/cmdline.txt`):

Find the line that contains `rootwait`. Right after `rootwait` add a space and:

```
modules-load=dwc2,g_mass_storage
```

Then add kernel module parameters (same line or in a separate file depending on distro). For Pi OS, parameters can be added after `rootwait`:

- `g_mass_storage.file=/var/lib/install-appliance/export/backing.bin`
- `g_mass_storage.removable=1`

Example (single line, truncated):

```
... rootwait modules-load=dwc2,g_mass_storage g_mass_storage.file=/var/lib/install-appliance/export/backing.bin g_mass_storage.removable=1 ...
```

**Note:** Some Raspberry Pi OS versions put kernel args in `config.txt` as `cmdline` or in `/boot/firmware/cmdline.txt`. Adjust path and syntax to match your image.

### 3. Reboot and test

```bash
sudo reboot
```

After boot, connect the Pi to the PC with a USB-C data cable. On the PC you should see a new removable disk with the contents of the backing file.

---

## Option B: configfs (flexible — change backing file without reboot)

Gadget is not loaded from cmdline. After boot, a script creates the gadget via configfs and attaches the chosen backing file. You can detach, change the file, and attach again without rebooting.

### 1. Enable dwc2 only (no g_mass_storage in cmdline)

**config.txt:** add `dtoverlay=dwc2` (as in Option A). Do not use `dr_mode=host` — use `dtoverlay=dwc2` or `dtoverlay=dwc2,dr_mode=peripheral` so the USB-C port can act as a gadget.

**cmdline.txt:** add only `modules-load=dwc2` after `rootwait`. Do **not** add `g_mass_storage` here.

### 2. Create backing file

Same as Option A, e.g.:

```bash
sudo mkdir -p /var/lib/install-appliance/export
sudo dd if=/dev/zero of=/var/lib/install-appliance/export/backing.bin bs=1M count=100
```

### 3. Use the provided script to start/stop gadget

From this repo, on the Pi:

```bash
# Start gadget with a specific backing file
sudo ./scripts/gadget-start.sh /var/lib/install-appliance/export/backing.bin

# Stop gadget (e.g. after unmounting on the host)
sudo ./scripts/gadget-stop.sh
```

See `scripts/gadget-start.sh` and `scripts/gadget-stop.sh` for the configfs sequence. The host (PC/server) must not have the disk mounted when you run `gadget-stop.sh` or change the backing file.

### 4. Test

- Run `gadget-start.sh` with your backing file.
- Connect Pi to PC via USB-C. PC should see the disk.
- When done, on PC eject/unmount the disk, then on Pi run `gadget-stop.sh`.

---

## File size and type

- **Raw file:** Any size. The host sees a disk of that size. For a blank “flash” use `dd if=/dev/zero of=...`.
- **ISO:** Use the ISO file directly as the backing file. The host sees it as a CD/DVD (or hybrid disk). Good for bootable installers (e.g. Proxmox).

---

## USB gadget when the app runs in Docker

The app can start/stop the gadget from inside the container **only if** the container has access to configfs and the backing file path is valid on the **host** (the kernel that drives the USB gadget runs on the host).

1. **Prerequisites:** Same as Option B (dtoverlay=dwc2, modules-load=dwc2). No `g_mass_storage` in cmdline.
2. **Host data directory:** Create and use a bind mount so the same path exists on the host:
   ```bash
   sudo mkdir -p /var/lib/install-appliance/isos /var/lib/install-appliance/export
   ```
3. **Run with gadget-enabled compose:** Use both compose files so the container gets configfs, privileged, and host path env:
   ```bash
   docker compose -f docker-compose.raspberry.yml -f docker-compose.raspberry-gadget.yml up -d
   ```
   This mounts `/var/lib/install-appliance` as `/data`, mounts `/sys/kernel/config`, runs the container privileged, and sets `INSTALL_APPLIANCE_HOST_DATA_PATH=/var/lib/install-appliance` so the kernel sees the host path for the backing file.
4. **In the UI:** Choose an ISO under "Backing file path", e.g. `/data/isos/proxmox-ve_9.1-1.iso`. The app will pass `/var/lib/install-appliance/isos/proxmox-ve_9.1-1.iso` to the gadget script so the host kernel can open it.
5. **Device name (BIOS):** Optionally set "Device name (BIOS)" before starting the gadget. This sets the USB product string; many server BIOS boot menus show this name for the USB disk (e.g. "Proxmox Install" instead of default "USB Mass Storage"). If empty, the script uses defaults: product "USB Mass Storage", manufacturer "RPi".
6. **Connect:** Plug the server into the Pi's **USB-C** port. The server should see the disk after you click "Start gadget" in the UI.

If you run the app with the default compose (named volume only, no configfs mount), the "Start gadget" button cannot work: the script would run inside the container where there is no configfs and no UDC.

## Troubleshooting

- **PC does not see a disk:** Check cable (must be data-capable). Ensure Pi is powered separately. For Option A, check that the path in `g_mass_storage.file=` exists at boot (e.g. use a path on rootfs, not a network mount that may be up later).
- **configfs / usb_gadget missing, or Start gadget returns 400:** On the Pi, check `/boot/firmware/config.txt`. You must have `dtoverlay=dwc2` and **not** `dr_mode=host`. If you have `dtoverlay=dwc2,dr_mode=host`, the USB-C is in host mode and cannot act as a gadget; change to `dtoverlay=dwc2` or `dtoverlay=dwc2,dr_mode=peripheral`, then reboot. After reboot, `ls /sys/kernel/config/usb_gadget` and `ls /sys/class/udc` should work.
- **Script fails with "bash\\r: No such file or directory":** The gadget scripts must use LF line endings (no CRLF). Repo has `.gitattributes` with `*.sh text eol=lf`; if scripts were edited on Windows, run `dos2unix scripts/gadget-*.sh` or re-checkout before building the image.
- **Permission denied on backing file:** Ensure the file is readable (e.g. `chmod 644`). For configfs, the script runs as root.
- **"Device busy" when stopping:** The host must unmount/eject the disk before you run `gadget-stop.sh`.
- **BIOS shows "USB HDD : Linux File-Stor Gadget" instead of "Proxmox Install":** The app sets the USB *device* strings (iProduct, iManufacturer) to your "Device name (BIOS)" value; on the Pi you can confirm with `cat /sys/kernel/config/usb_gadget/g1/strings/0x409/product` (shows "Proxmox Install"). Many BIOSes, however, display the USB *interface* string (iInterface), which is set by the kernel driver `f_mass_storage` and is hardcoded as "Linux File-Stor Gadget" (including the "Stor" typo). There is no configfs attribute to override the interface string; changing it would require patching the kernel (`drivers/usb/gadget/function/f_mass_storage.c`) and rebuilding. On some firmware the device name does appear—depends on the BIOS.
- **App in Docker, device not visible:** Use the gadget compose so the container has configfs and the host path: `docker compose -f docker-compose.raspberry.yml -f docker-compose.raspberry-gadget.yml up -d`. Ensure dtoverlay=dwc2 (and no dr_mode=host) and modules-load=dwc2 on the Pi, and the backing file path on the host (e.g. `/var/lib/install-appliance/isos/xxx.iso`) exists.

## Readiness

When you can boot the Pi, connect it to a PC with USB-C, and the PC shows a new removable disk with the contents of your backing file, Step 0 is done. Next: scripts to prepare the image (e.g. inject answer.toml) and switch the gadget to that image (Phase 1).
