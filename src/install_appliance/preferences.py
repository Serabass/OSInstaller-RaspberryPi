"""Persistent preferences: recent ISO URLs and settings (max 20 each). Stored in data dir, independent of cache."""

import json
from pathlib import Path
from typing import Any

from install_appliance.config import DATA_ROOT

PREFS_FILE = DATA_ROOT / "preferences.json"
MAX_RECENT = 20


def _load() -> dict[str, Any]:
    if not PREFS_FILE.is_file():
        return {"recent_iso_urls": [], "recent_settings": []}
    try:
        data = json.loads(PREFS_FILE.read_text(encoding="utf-8"))
        return {
            "recent_iso_urls": list(data.get("recent_iso_urls") or [])[: MAX_RECENT * 2],
            "recent_settings": list(data.get("recent_settings") or [])[: MAX_RECENT * 2],
        }
    except Exception:
        return {"recent_iso_urls": [], "recent_settings": []}


def _save(data: dict[str, Any]) -> None:
    PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PREFS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def get_preferences() -> dict[str, Any]:
    """Return { recent_iso_urls: str[], recent_settings: dict[] }, each list up to MAX_RECENT."""
    data = _load()
    return {
        "recent_iso_urls": data["recent_iso_urls"][:MAX_RECENT],
        "recent_settings": data["recent_settings"][:MAX_RECENT],
    }


def add_recent_iso_url(url: str) -> None:
    url = (url or "").strip()
    if not url:
        return
    data = _load()
    urls = data["recent_iso_urls"]
    if url in urls:
        urls.remove(url)
    urls.insert(0, url)
    data["recent_iso_urls"] = urls[:MAX_RECENT]
    _save(data)


def add_recent_settings(settings: dict[str, Any]) -> None:
    if not settings:
        return
    # Normalize: only keep fields we care about
    entry = {
        "fqdn": str(settings.get("fqdn", "")).strip() or "pve.local",
        "timezone": str(settings.get("timezone", "")).strip() or "UTC",
        "disk_list": str(settings.get("disk_list", "")).strip() or "sda",
        "proxmox_version": str(settings.get("proxmox_version", "")).strip() or "9.1",
    }
    if settings.get("root_password") is not None:
        entry["root_password"] = str(settings.get("root_password", ""))
    data = _load()
    presets = data["recent_settings"]
    # Dedup by fingerprint (same fqdn+tz+disks)
    fp = (entry.get("fqdn"), entry.get("timezone"), entry.get("disk_list"))
    presets = [p for p in presets if (p.get("fqdn"), p.get("timezone"), p.get("disk_list")) != fp]
    presets.insert(0, entry)
    data["recent_settings"] = presets[:MAX_RECENT]
    _save(data)


def merge_preferences(add_iso_url: str | None = None, add_settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Add one URL and/or one settings entry, then return current preferences."""
    if add_iso_url:
        add_recent_iso_url(add_iso_url)
    if add_settings:
        add_recent_settings(add_settings)
    return get_preferences()
