"""Export control: start/stop gadget with backing file (calls host scripts or runs in container with configfs)."""

import os
import subprocess
from pathlib import Path
from install_appliance.config import (
    GADGET_START_SCRIPT,
    GADGET_STOP_SCRIPT,
    EXPORT_DIR,
    HOST_DATA_PATH,
)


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


def start_gadget(backing_file: str | Path) -> tuple[bool, str]:
    """Start USB gadget with given backing file. Returns (success, message)."""
    path = Path(backing_file)
    if not path.is_file():
        return False, f"Backing file not found: {path}"
    gadget_path = _backing_path_for_gadget(path)
    try:
        subprocess.run(
            _gadget_cmd([str(GADGET_START_SCRIPT), str(gadget_path)]),
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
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
            timeout=10,
        )
        return True, "Gadget stopped"
    except subprocess.CalledProcessError as e:
        return False, e.stderr or str(e) or "gadget-stop failed"
    except FileNotFoundError:
        return False, f"Script not found: {GADGET_STOP_SCRIPT}"
    except subprocess.TimeoutExpired:
        return False, "gadget-stop timed out"
