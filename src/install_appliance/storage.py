"""Storage paths and ISO/profile listing (host paths)."""

from pathlib import Path
from install_appliance.config import ISOS_DIR, PROFILES_DIR, EXPORT_DIR, CACHE_DIR


def ensure_dirs() -> None:
    """Create data directories if missing."""
    for d in (ISOS_DIR, PROFILES_DIR, EXPORT_DIR, CACHE_DIR):
        d.mkdir(parents=True, exist_ok=True)


def list_iso_files() -> list[dict]:
    """List ISO files in ISOS_DIR. Returns list of {name, path, size}."""
    ensure_dirs()
    out = []
    for f in ISOS_DIR.iterdir():
        if f.is_file() and f.suffix.lower() in (".iso", ".bin"):
            out.append({
                "name": f.name,
                "path": str(f),
                "size": f.stat().st_size,
            })
    return sorted(out, key=lambda x: x["name"])


def list_profiles() -> list[dict]:
    """List profile files (YAML/JSON) in PROFILES_DIR."""
    ensure_dirs()
    out = []
    for f in PROFILES_DIR.iterdir():
        if f.is_file() and f.suffix.lower() in (".yaml", ".yml", ".json"):
            out.append({"id": f.stem, "name": f.stem, "path": str(f)})
    return sorted(out, key=lambda x: x["id"])
