"""Build ISO: cache key, fetch base ISO, run prepare-iso, return path."""

import hashlib
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from builder.answer_toml import params_to_answer, emit_toml


BUILT_DIR = Path(os.environ.get("BUILT_DIR", "/data/built"))
BASE_DIR = Path(os.environ.get("BASE_DIR", "/data/base"))
CACHE_BASE_URL = os.environ.get("CACHE_BASE_URL", "http://cache")
PREPARE_TIMEOUT = int(os.environ.get("PREPARE_ISO_TIMEOUT", "300"))
SSL_VERIFY = os.environ.get("DOWNLOAD_SSL_VERIFY", "0").lower() not in ("0", "false", "no")

# Versions for warm cache: only latest by default (faster tests)
PROXMOX_VERSION_LATEST = "9.1"
PROXMOX_VERSIONS = ["9.1", "9.0", "8.4", "8.2"]
CACHE_WARM_TIMEOUT = int(os.environ.get("CACHE_WARM_TIMEOUT", "3600"))


def _normalize_params(params: dict[str, Any]) -> dict[str, Any]:
    """Sort keys and drop None/empty for stable cache key."""
    out = {}
    for k, v in sorted(params.items()):
        if v is None or v == "":
            continue
        if isinstance(v, dict):
            out[k] = _normalize_params(v)
        elif isinstance(v, list):
            out[k] = sorted(v) if v and isinstance(v[0], str) else v
        else:
            out[k] = v
    return out


def cache_key(params: dict[str, Any], proxmox_version: str) -> str:
    """Stable hash for built ISO cache (baked mode)."""
    normalized = _normalize_params(params)
    payload = json.dumps(normalized, sort_keys=True) + "\n" + proxmox_version
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def cache_key_http(raspberry_ip: str, proxmox_version: str, port: int = 80, use_https: bool = False) -> str:
    """Stable hash for built ISO cache (http-fetch mode)."""
    scheme = "https" if use_https else "http"
    payload = f"{scheme}\n{raspberry_ip}\n{port}\n{proxmox_version}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _ensure_base_iso(version: str, progress_callback=None) -> Path:
    """Download base ISO from cache if not present; return local path."""
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    name = f"proxmox-ve_{version}-1.iso"
    local = BASE_DIR / name
    if local.is_file():
        if progress_callback:
            progress_callback("base_iso_cached", f"Base ISO {name} already in cache")
        return local
    if progress_callback:
        progress_callback("fetching_base_iso", f"Downloading base ISO {name} from cache...")
    url = f"{CACHE_BASE_URL.rstrip('/')}/iso/{name}"
    req = urllib.request.Request(url, headers={"User-Agent": "prox-server-builder/1.0"})
    if not SSL_VERIFY:
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
        resp = opener.open(req, timeout=3600)
    else:
        resp = urllib.request.urlopen(req, timeout=3600, context=ssl.create_default_context())
    try:
        with open(local, "wb") as f:
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
    finally:
        resp.close()
    if progress_callback:
        progress_callback("base_iso_ready", f"Base ISO {name} ready")
    return local


def _run_prepare_iso(source_iso: Path, answer_path: Path, work_dir: Path) -> Path:
    """Run proxmox-auto-install-assistant prepare-iso (baked answer); return path to built ISO."""
    subprocess.run(
        [
            "proxmox-auto-install-assistant",
            "validate-answer",
            str(answer_path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(work_dir),
    )
    out_path = work_dir / (source_iso.stem + "-auto-from-iso.iso")
    subprocess.run(
        [
            "proxmox-auto-install-assistant",
            "prepare-iso",
            str(source_iso),
            "--fetch-from",
            "iso",
            "--answer-file",
            str(answer_path),
            "--output",
            str(out_path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=PREPARE_TIMEOUT,
        cwd=str(work_dir),
    )
    if not out_path.is_file():
        raise FileNotFoundError(f"prepare-iso did not create {out_path}")
    return out_path


def _run_prepare_iso_http(source_iso: Path, answer_url: str, work_dir: Path) -> Path:
    """Run prepare-iso with --fetch-from http --url <answer_url>. No local answer file."""
    out_name = source_iso.stem + "-auto-from-http.iso"
    out_path = work_dir / out_name
    subprocess.run(
        [
            "proxmox-auto-install-assistant",
            "prepare-iso",
            str(source_iso),
            "--fetch-from",
            "http",
            "--url",
            answer_url,
            "--output",
            str(out_path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=PREPARE_TIMEOUT,
        cwd=str(work_dir),
    )
    if not out_path.is_file():
        raise FileNotFoundError(f"prepare-iso did not create {out_path}")
    return out_path


def build_iso(params: dict[str, Any], proxmox_version: str) -> Path:
    """
    Ensure built ISO exists in BUILT_DIR for given params+version.
    Return path to the ISO file (from cache or after building).
    """
    key = cache_key(params, proxmox_version)
    BUILT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = BUILT_DIR / f"{key}.iso"
    if out_file.is_file():
        return out_file

    base_iso = _ensure_base_iso(proxmox_version)
    answer = params_to_answer(params)
    toml_str = emit_toml(answer)
    with tempfile.TemporaryDirectory(prefix="prox_build_") as work_dir:
        work = Path(work_dir)
        answer_path = work / "answer.toml"
        answer_path.write_text(toml_str, encoding="utf-8")
        prepared = _run_prepare_iso(base_iso, answer_path, work)
        shutil.move(str(prepared), str(out_file))
    return out_file


def build_iso_http(
    raspberry_ip: str,
    proxmox_version: str,
    port: int = 80,
    use_https: bool = False,
    progress_callback=None,
) -> Path:
    """
    Build ISO with --fetch-from http --url "http(s)://<raspberry_ip>:<port>/proxmox/answer.toml".
    Answer is served by the Raspberry at install time; this ISO only embeds the URL.
    progress_callback(step: str, message: str) is called at each step.
    """
    def cb(step: str, message: str) -> None:
        if progress_callback:
            progress_callback(step, message)

    key = cache_key_http(raspberry_ip, proxmox_version, port, use_https)
    BUILT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = BUILT_DIR / f"{key}.iso"
    if out_file.is_file():
        cb("cached", f"ISO already built (cache key {key[:8]}...)")
        return out_file

    cb("started", "Build started")
    scheme = "https" if use_https else "http"
    if port == 80 and not use_https:
        base_url = f"{scheme}://{raspberry_ip}"
    else:
        base_url = f"{scheme}://{raspberry_ip}:{port}"
    answer_url = f"{base_url}/proxmox/answer.toml"

    base_iso = _ensure_base_iso(proxmox_version, progress_callback=cb)
    cb("running_prepare_iso", "Running proxmox-auto-install-assistant prepare-iso (this may take a few minutes)...")
    with tempfile.TemporaryDirectory(prefix="prox_build_") as work_dir:
        work = Path(work_dir)
        prepared = _run_prepare_iso_http(base_iso, answer_url, work)
        shutil.move(str(prepared), str(out_file))
    cb("done", "ISO ready")
    return out_file


def warm_cache(versions: list[str] | None = None) -> list[dict[str, str]]:
    """
    Request Proxmox base ISO(s) from cache (nginx) so they get downloaded and cached.
    By default only latest version (9.1) for faster runs. Stream-read to avoid loading full ISO into memory.
    Returns list of {version, status}.
    """
    to_warm = versions if versions is not None else [PROXMOX_VERSION_LATEST]
    base = CACHE_BASE_URL.rstrip("/")
    results = []
    chunk_size = 1024 * 1024
    for version in to_warm:
        name = f"proxmox-ve_{version}-1.iso"
        url = f"{base}/iso/{name}"
        req = urllib.request.Request(url, headers={"User-Agent": "prox-server-builder/1.0"})
        try:
            if not SSL_VERIFY:
                opener = urllib.request.build_opener(
                    urllib.request.HTTPSHandler(context=ssl._create_unverified_context())
                )
                resp = opener.open(req, timeout=CACHE_WARM_TIMEOUT)
            else:
                resp = urllib.request.urlopen(req, timeout=CACHE_WARM_TIMEOUT, context=ssl.create_default_context())
            with resp:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
            results.append({"version": version, "status": "ok"})
        except Exception as e:
            results.append({"version": version, "status": "error", "detail": str(e)})
    return results
