"""Configuration from environment."""

from pathlib import Path
import os

DATA_ROOT = Path(os.environ.get("INSTALL_APPLIANCE_DATA", "/var/lib/install-appliance"))
ISOS_DIR = DATA_ROOT / "isos"
PROFILES_DIR = DATA_ROOT / "profiles"
CACHE_DIR = DATA_ROOT / "cache"
EXPORT_DIR = DATA_ROOT / "export"
CONFIG_DIR = Path(os.environ.get("INSTALL_APPLIANCE_CONFIG", str(DATA_ROOT / "config")))

GADGET_START_SCRIPT = Path(os.environ.get("INSTALL_APPLIANCE_GADGET_START", "/usr/local/bin/gadget-start.sh"))
GADGET_STOP_SCRIPT = Path(os.environ.get("INSTALL_APPLIANCE_GADGET_STOP", "/usr/local/bin/gadget-stop.sh"))
# When running in Docker with bind mount: host path for /data (e.g. /var/lib/install-appliance). Used so gadget kernel sees a valid host path.
HOST_DATA_PATH = os.environ.get("INSTALL_APPLIANCE_HOST_DATA_PATH", "").strip() or None
PREPARE_ISO_SCRIPT = Path(os.environ.get("INSTALL_APPLIANCE_PREPARE_ISO", "/usr/local/bin/prepare-iso.sh"))

HOST = os.environ.get("INSTALL_APPLIANCE_HOST", "0.0.0.0")
PORT = int(os.environ.get("INSTALL_APPLIANCE_PORT", "80"))

# Set to "0", "false", "no" to skip SSL verification for ISO downloads (e.g. behind proxy with cert)
DOWNLOAD_SSL_VERIFY = os.environ.get("INSTALL_APPLIANCE_DOWNLOAD_SSL_VERIFY", "1").lower() not in ("0", "false", "no")

# Timeout in seconds for ISO/download HTTP requests (large files)
DOWNLOAD_TIMEOUT = int(os.environ.get("INSTALL_APPLIANCE_DOWNLOAD_TIMEOUT", "3600"))
