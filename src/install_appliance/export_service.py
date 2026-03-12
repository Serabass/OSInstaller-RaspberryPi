"""Export control: start/stop gadget with backing file (calls host scripts or runs in container with configfs)."""

import os
import subprocess
from pathlib import Path
from typing import Any

from install_appliance.config import (
    GADGET_START_SCRIPT,
    GADGET_STOP_SCRIPT,
    EXPORT_DIR,
    HOST_DATA_PATH,
)

CONFIGFS = Path("/sys/kernel/config/usb_gadget")
UDC_CLASS = Path("/sys/class/udc")
GADGET_NAME = "g1"


def _backing_path_for_gadget(backing_file: str | Path) -> Path:
    """Return path to pass to gadget script. In Docker with HOST_DATA_PATH, convert /data -> host path (kernel needs host path)."""
    path = Path(backing_file)
    if HOST_DATA_PATH and str(path).startswith("/data/"):
        path = Path(HOST_DATA_PATH) / str(path)[len("/data/") :].lstrip("/")
    return path


def _gadget_cmd(cmd: list[str]) -> list[str]:
    """Prepend sudo only when not running as root (e.g. on host); in container we run as root."""
    if os.geteuid() == 0:
        return cmd
    return ["sudo"] + cmd


def start_gadget(
    backing_file: str | Path,
    *,
    product: str | None = None,
    manufacturer: str | None = None,
    serial: str | None = None,
) -> tuple[bool, str]:
    """Start USB gadget with given backing file. Optional product/manufacturer/serial set USB strings (visible in BIOS). Returns (success, message)."""
    path = Path(backing_file)
    if not path.is_file():
        return False, f"Backing file not found: {path}"
    gadget_path = _backing_path_for_gadget(path)
    env = os.environ.copy()
    if product is not None:
        env["PRODUCT"] = product
    if manufacturer is not None:
        env["MANUFACTURER"] = manufacturer
    if serial is not None:
        env["SERIAL"] = serial
    try:
        subprocess.run(
            _gadget_cmd([str(GADGET_START_SCRIPT), str(gadget_path)]),
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        return True, "Gadget started"
    except subprocess.CalledProcessError as e:
        return False, e.stderr or str(e) or "gadget-start failed"
    except FileNotFoundError:
        return False, f"Script not found: {GADGET_START_SCRIPT}"
    except subprocess.TimeoutExpired:
        return False, "gadget-start timed out"


def stop_gadget() -> tuple[bool, str]:
    """Stop USB gadget."""
    try:
        subprocess.run(
            _gadget_cmd([str(GADGET_STOP_SCRIPT)]),
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return True, "Gadget stopped"
    except subprocess.CalledProcessError as e:
        return False, e.stderr or str(e) or "gadget-stop failed"
    except FileNotFoundError:
        return False, f"Script not found: {GADGET_STOP_SCRIPT}"
    except subprocess.TimeoutExpired:
        return False, "gadget-stop timed out"


def get_gadget_status() -> dict[str, Any]:
    """
    Probe configfs/UDC to see if gadget mode is ready and if gadget is currently active.
    Returns dict: configfs_ok, udc_ok, gadget_active, backing_file, message.
    """
    result: dict[str, Any] = {
        "configfs_ok": False,
        "udc_ok": False,
        "gadget_active": False,
        "backing_file": None,
        "udc_name": None,
        "message": "",
    }
    if not CONFIGFS.is_dir():
        result["message"] = "configfs not found (no /sys/kernel/config/usb_gadget). Enable dwc2 and reboot."
        return result
    result["configfs_ok"] = True

    try:
        udcs = list(UDC_CLASS.iterdir()) if UDC_CLASS.is_dir() else []
    except Exception:
        udcs = []
    if not udcs:
        result["message"] = "No UDC. Check dtoverlay=dwc2 and that dr_mode is not host; reboot."
        return result
    result["udc_ok"] = True
    result["udc_name"] = udcs[0].name if udcs else None

    gadget_dir = CONFIGFS / GADGET_NAME
    if not gadget_dir.is_dir():
        result["message"] = "Gadget not started. Start from UI or run gadget-start.sh."
        return result

    udc_file = gadget_dir / "UDC"
    try:
        if udc_file.is_file():
            bound = udc_file.read_text().strip()
            if bound:
                result["gadget_active"] = True
                result["message"] = "Gadget is active; server/PC should see disk when connected via USB-C."
                lun_file = gadget_dir / "functions/mass_storage.usb0/lun.0/file"
                if lun_file.is_file():
                    result["backing_file"] = lun_file.read_text().strip()
            else:
                result["message"] = "Gadget dir exists but not bound to UDC."
        else:
            result["message"] = "Gadget dir exists, UDC not bound."
    except Exception as e:
        result["message"] = str(e)
    return result
