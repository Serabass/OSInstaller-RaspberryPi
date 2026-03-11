"""ISO download: by URL or by Proxmox version. Background jobs with status."""

import hashlib
import queue
import re
import ssl
import threading
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from install_appliance.config import ISOS_DIR, CACHE_DIR, DOWNLOAD_SSL_VERIFY, DOWNLOAD_TIMEOUT


def _ssl_context() -> ssl.SSLContext:
    """SSL context for downloads; skips verification if DOWNLOAD_SSL_VERIFY is False."""
    if DOWNLOAD_SSL_VERIFY:
        return ssl.create_default_context()
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

PROXMOX_BASE = "https://download.proxmox.com/iso"
SHA256SUMS_URL = f"{PROXMOX_BASE}/SHA256SUMS"

# In-memory job status (lost on restart)
_download_jobs: dict[str, dict] = {}
_job_counter = 0
_lock = threading.Lock()
# Queue for WebSocket: (job_id, status_snapshot). Filled by download threads, consumed by async task.
_download_notify_queue: queue.Queue = queue.Queue()


def get_download_notify_queue() -> queue.Queue:
    return _download_notify_queue


def _notify_progress(job_id: str) -> None:
    """Push current job status to queue for WebSocket broadcast (call from download thread)."""
    with _lock:
        if job_id not in _download_jobs:
            return
        snapshot = {k: v for k, v in _download_jobs[job_id].items() if not k.startswith("_")}
    try:
        _download_notify_queue.put_nowait((job_id, snapshot))
    except queue.Full:
        pass


def _next_job_id() -> str:
    global _job_counter
    with _lock:
        _job_counter += 1
        return f"dl_{_job_counter}"


def _get_filename_from_url(url: str) -> str:
    """Extract filename from URL or use last path segment."""
    parts = url.rstrip("/").split("/")
    for p in reversed(parts):
        if p and "=" not in p:
            return p
    return "downloaded.iso"


def _fetch_proxmox_sha256sums() -> dict[str, str]:
    """Return dict: filename -> sha256 hex."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / "proxmox-SHA256SUMS.txt"
    try:
        req = urllib.request.Request(SHA256SUMS_URL, headers={"User-Agent": "Install-Appliance/1.0"})
        with urllib.request.urlopen(req, timeout=60, context=_ssl_context()) as resp:
            cache_file.write_bytes(resp.read())
    except Exception:
        if cache_file.exists():
            pass
        else:
            return {}
    out = {}
    for line in cache_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"^([a-fA-F0-9]{64})\s+\*?(.+)$", line.strip())
        if m:
            out[m.group(2).strip()] = m.group(1).lower()
    return out


def download_by_url(url: str, job_id: str) -> None:
    """Download file from URL to ISOS_DIR. Updates job status."""
    dest_name = _get_filename_from_url(url)
    dest = ISOS_DIR / dest_name
    ISOS_DIR.mkdir(parents=True, exist_ok=True)
    _download_jobs[job_id]["status"] = "downloading"
    _download_jobs[job_id]["progress_pct"] = 0
    _notify_progress(job_id)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Install-Appliance/1.0"})
        with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT, context=_ssl_context()) as resp:
            total = int(resp.headers.get("Content-Length", 0) or 0)
            downloaded = 0
            last_notify_pct = 0
            with open(dest, "wb") as f:
                chunk_size = 1024 * 512
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = min(99, int(100 * downloaded / total))
                        _download_jobs[job_id]["progress_pct"] = pct
                        if pct >= last_notify_pct + 2 or pct >= 99:
                            _notify_progress(job_id)
                            last_notify_pct = pct
        _download_jobs[job_id]["status"] = "done"
        _download_jobs[job_id]["progress_pct"] = 100
        _download_jobs[job_id]["path"] = str(dest)
        _download_jobs[job_id]["name"] = dest_name
        _notify_progress(job_id)
    except Exception as e:
        _download_jobs[job_id]["status"] = "error"
        _download_jobs[job_id]["error"] = str(e)
        if dest.exists():
            dest.unlink(missing_ok=True)
        _notify_progress(job_id)


def _sha256_file(path: Path, progress_callback: Optional[Callable[[int], None]] = None) -> str:
    """Compute SHA256 of file; optional progress_callback(percent)."""
    size = path.stat().st_size
    hasher = hashlib.sha256()
    read = 0
    with open(path, "rb") as f:
        chunk_size = 1024 * 512
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
            read += len(chunk)
            if progress_callback and size > 0:
                progress_callback(min(99, int(100 * read / size)))
    return hasher.hexdigest().lower()


def download_proxmox_version(version: str, job_id: str) -> None:
    """Download Proxmox VE ISO by version (e.g. 9.1, 9.0, 8.4), verify SHA256. Uses existing file if present and checksum matches."""
    version = version.strip()
    if not re.match(r"^[\d.]+$", version):
        _download_jobs[job_id]["status"] = "error"
        _download_jobs[job_id]["error"] = f"Invalid version: {version}"
        return
    iso_name = f"proxmox-ve_{version}-1.iso"
    url = f"{PROXMOX_BASE}/{iso_name}"
    dest = ISOS_DIR / iso_name
    ISOS_DIR.mkdir(parents=True, exist_ok=True)

    def notify_pct(pct: int) -> None:
        _download_jobs[job_id]["progress_pct"] = pct
        _notify_progress(job_id)

    # If file already exists, verify SHA256 and skip download if OK
    if dest.is_file():
        _download_jobs[job_id]["status"] = "downloading"
        _download_jobs[job_id]["progress_pct"] = 0
        _download_jobs[job_id]["name"] = iso_name
        _notify_progress(job_id)
        try:
            sums = _fetch_proxmox_sha256sums()
            expected_sha = sums.get(iso_name)
            if expected_sha:
                _download_jobs[job_id]["status"] = "verifying"
                _notify_progress(job_id)
                actual = _sha256_file(dest, progress_callback=notify_pct)
                if actual == expected_sha:
                    _download_jobs[job_id]["status"] = "done"
                    _download_jobs[job_id]["progress_pct"] = 100
                    _download_jobs[job_id]["path"] = str(dest)
                    _notify_progress(job_id)
                    return
                dest.unlink(missing_ok=True)
        except Exception as e:
            if dest.exists():
                dest.unlink(missing_ok=True)
            _download_jobs[job_id]["status"] = "error"
            _download_jobs[job_id]["error"] = str(e)
            _notify_progress(job_id)
            return

    _download_jobs[job_id]["status"] = "downloading"
    _download_jobs[job_id]["progress_pct"] = 0
    _notify_progress(job_id)
    try:
        sums = _fetch_proxmox_sha256sums()
        expected_sha = sums.get(iso_name)
        req = urllib.request.Request(url, headers={"User-Agent": "Install-Appliance/1.0"})
        with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT, context=_ssl_context()) as resp:
            total = int(resp.headers.get("Content-Length", 0) or 0)
            downloaded = 0
            hasher = hashlib.sha256()
            last_notify_pct = 0
            with open(dest, "wb") as f:
                chunk_size = 1024 * 512
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    hasher.update(chunk)
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = min(99, int(100 * downloaded / total))
                        _download_jobs[job_id]["progress_pct"] = pct
                        if pct >= last_notify_pct + 2 or pct >= 99:
                            _notify_progress(job_id)
                            last_notify_pct = pct
        if expected_sha:
            actual = hasher.hexdigest().lower()
            if actual != expected_sha:
                dest.unlink(missing_ok=True)
                _download_jobs[job_id]["status"] = "error"
                _download_jobs[job_id]["error"] = f"SHA256 mismatch (expected {expected_sha[:16]}..., got {actual[:16]}...)"
                _notify_progress(job_id)
                return
        _download_jobs[job_id]["status"] = "done"
        _download_jobs[job_id]["progress_pct"] = 100
        _download_jobs[job_id]["path"] = str(dest)
        _download_jobs[job_id]["name"] = iso_name
        _notify_progress(job_id)
    except Exception as e:
        _download_jobs[job_id]["status"] = "error"
        _download_jobs[job_id]["error"] = str(e)
        if dest.exists():
            dest.unlink(missing_ok=True)
        _notify_progress(job_id)


def start_download(url: Optional[str] = None, proxmox_version: Optional[str] = None) -> dict:
    """Start a download job. Returns { job_id, status }. Exactly one of url or proxmox_version must be set."""
    if url and proxmox_version:
        return {"job_id": "", "error": "Provide either url or proxmox_version, not both"}
    if not url and not proxmox_version:
        return {"job_id": "", "error": "Provide url or proxmox_version"}
    job_id = _next_job_id()
    with _lock:
        _download_jobs[job_id] = {
            "status": "starting",
            "progress_pct": 0,
            "path": None,
            "name": None,
            "error": None,
        }
    if url:
        t = threading.Thread(target=download_by_url, args=(url.strip(), job_id))
    else:
        t = threading.Thread(target=download_proxmox_version, args=(proxmox_version.strip(), job_id))
    t.daemon = True
    t.start()
    return {"job_id": job_id, "status": "starting"}


def get_download_status(job_id: str) -> Optional[dict]:
    """Return current job status."""
    with _lock:
        return _download_jobs.get(job_id)


def get_proxmox_versions() -> list[str]:
    """Return list of known Proxmox versions (for dropdown)."""
    return ["9.1", "9.0", "8.4", "8.2"]
