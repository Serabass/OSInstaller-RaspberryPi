"""FastAPI application and routes."""

import asyncio
import json
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any
from fastapi import FastAPI, HTTPException, Body, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from install_appliance.config import EXPORT_DIR, ISOS_DIR, PREPARE_ISO_SCRIPT
from install_appliance.preferences import get_preferences, merge_preferences
from install_appliance.generators.proxmox import (
    profile_params_to_proxmox_answer,
    emit_toml,
)
from install_appliance.storage import ensure_dirs, list_iso_files, list_profiles
from install_appliance.export_service import start_gadget, stop_gadget, get_gadget_status
from install_appliance.ssh_prepare_iso import run_prepare_iso_via_ssh
from install_appliance.download import (
    start_download,
    get_download_status,
    get_proxmox_versions,
    get_download_notify_queue,
)

app = FastAPI(title="Install Appliance", version="0.1.0")

# job_id -> list of WebSocket for progress broadcast
_ws_connections: dict[str, list[WebSocket]] = {}
_ws_lock = asyncio.Lock()
_broadcast_task: asyncio.Task | None = None


@app.on_event("startup")
async def startup():
    ensure_dirs()
    global _broadcast_task
    _broadcast_task = asyncio.create_task(_broadcast_download_progress())


async def _broadcast_download_progress():
    """Background task: read from queue and send to WebSocket clients."""
    q = get_download_notify_queue()
    while True:
        try:
            job_id, snapshot = await asyncio.to_thread(q.get)
            async with _ws_lock:
                conns = _ws_connections.get(job_id, [])[:]
            for ws in conns:
                try:
                    await ws.send_json(snapshot)
                except Exception:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception:
            continue


@app.get("/api/isos", response_model=list)
def api_list_isos():
    """List available ISO files."""
    return list_iso_files()


@app.delete("/api/isos")
def api_delete_iso(body: dict[str, Any] = Body(default_factory=dict)):
    """Delete an ISO file. Body: { \"path\": \"/data/isos/filename.iso\" }. Path must be inside ISOS_DIR."""
    path_raw = (body.get("path") or "").strip()
    if not path_raw:
        raise HTTPException(status_code=400, detail="path required")
    path = Path(path_raw).resolve()
    isos_dir = Path(ISOS_DIR).resolve()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not a file or not found")
    try:
        path.relative_to(isos_dir)
    except ValueError:
        raise HTTPException(status_code=400, detail="Path must be inside isos directory")
    path.unlink()
    return {"ok": True, "message": f"Deleted {path.name}"}


@app.get("/api/profiles", response_model=list)
def api_list_profiles():
    """List install profiles."""
    return list_profiles()


@app.get("/api/preferences")
def api_get_preferences():
    """Recent ISO URLs and settings (max 20 each). Stored in data dir, independent of cache."""
    return get_preferences()


@app.post("/api/preferences")
def api_merge_preferences(body: dict[str, Any] = Body(default_factory=dict)):
    """Add one recent ISO URL and/or one settings preset; returns updated preferences. Max 20 each."""
    add_iso_url = (body.get("add_iso_url") or "").strip() or None
    add_settings = body.get("add_settings")
    if add_settings is not None and not isinstance(add_settings, dict):
        add_settings = None
    return merge_preferences(add_iso_url=add_iso_url, add_settings=add_settings)


def _get_answer_toml_content() -> str:
    """Return current answer.toml from export dir, or raise 404."""
    answer_path = Path(EXPORT_DIR) / "answer.toml"
    if not answer_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="answer.toml not found. In the UI: set Proxmox params and click Generate answer.toml, or Prepare autoinstall ISO.",
        )
    return answer_path.read_text(encoding="utf-8")


@app.get("/answer.toml", response_class=PlainTextResponse)
def serve_answer_toml_get():
    """Serve current answer.toml for Proxmox automated install (fetch-from http). Use this URL when preparing ISO with --fetch-from http --url http://<rpi-ip>/answer.toml"""
    return _get_answer_toml_content()


@app.get("/answer", response_class=PlainTextResponse)
def serve_answer_get():
    """Canonical route: answer is always pulled from this device (Raspberry). Same as /proxmox/answer.toml. Builder uses --fetch-from http --url http://<rpi-ip>/proxmox/answer.toml"""
    return _get_answer_toml_content()


@app.post("/answer", response_class=PlainTextResponse)
def serve_answer_post():
    """Same as GET /answer; installer may POST here."""
    return _get_answer_toml_content()


@app.get("/proxmox/answer.toml", response_class=PlainTextResponse)
def serve_proxmox_answer_toml_get():
    """Same as /answer.toml; use with --fetch-from http --url http://<rpi-ip>/proxmox/answer.toml"""
    return _get_answer_toml_content()


@app.post("/answer.toml", response_class=PlainTextResponse)
def serve_answer_toml_post():
    """Same as GET; Proxmox installer sends POST with JSON (machine info). We ignore body and return the same answer.toml."""
    return _get_answer_toml_content()


@app.post("/proxmox/answer.toml", response_class=PlainTextResponse)
def serve_proxmox_answer_toml_post():
    """Same as POST /answer.toml; installer may POST here when using --fetch-from http --url .../proxmox/answer.toml"""
    return _get_answer_toml_content()


@app.get("/api/self-ip")
def api_self_ip(request: Request):
    """Return this device IP (and port) as seen by the client. Use Host header so the UI can pass it to the builder when preparing ISO with --fetch-from http."""
    host = (request.headers.get("host") or "").strip()
    if ":" in host:
        ip, port_str = host.rsplit(":", 1)
        try:
            port = int(port_str)
        except ValueError:
            port = 80
        return {"ip": ip.strip(), "port": port}
    return {"ip": host or "127.0.0.1", "port": 80}


@app.post("/api/fetch-iso-from-builder")
def api_fetch_iso_from_builder(
    request: Request,
    body: dict[str, Any] = Body(default_factory=dict),
):
    """
    Ask the builder server to build an ISO with --fetch-from http pointing at this Raspberry, then download the ISO and save to local ISOS_DIR.
    Body: builder_url (required), proxmox_version (optional, default 9.1), raspberry_ip (optional, default from Host), raspberry_port (optional, default 80), use_https (optional, default false).
    Requires export/answer.toml to exist (generate in UI first).
    """
    builder_url = (body.get("builder_url") or "").strip()
    if not builder_url:
        raise HTTPException(status_code=400, detail="builder_url required (e.g. http://192.168.1.50:8081)")
    base = builder_url.rstrip("/")
    if not base.startswith("http://") and not base.startswith("https://"):
        raise HTTPException(status_code=400, detail="builder_url must be http:// or https://")
    # Ensure answer exists so /proxmox/answer.toml will serve it when the installer runs
    answer_path = Path(EXPORT_DIR) / "answer.toml"
    if not answer_path.is_file():
        raise HTTPException(
            status_code=400,
            detail="answer.toml not found. Generate it in the UI (set Proxmox params and click Generate answer.toml) then try again.",
        )
    raspberry_ip = (body.get("raspberry_ip") or "").strip()
    if not raspberry_ip:
        host = (request.headers.get("host") or "").strip()
        if ":" in host:
            raspberry_ip = host.rsplit(":", 1)[0].strip()
        else:
            raspberry_ip = host or "127.0.0.1"
    raspberry_port = int(body.get("raspberry_port") or 80)
    use_https = bool(body.get("use_https"))
    proxmox_version = str(body.get("proxmox_version") or "9.1").strip()
    if "." not in proxmox_version:
        raise HTTPException(status_code=400, detail="proxmox_version must be like 9.1")
    payload = {
        "raspberry_ip": raspberry_ip,
        "raspberry_port": raspberry_port,
        "use_https": use_https,
        "proxmox_version": proxmox_version,
    }
    for key in ("fqdn", "root_password", "timezone", "disk_list", "keyboard", "country", "mailto"):
        if body.get(key) not in (None, ""):
            payload[key] = body[key]
    if isinstance(body.get("disk_list"), list):
        payload["disk_list"] = body["disk_list"]
    url = f"{base}/api/build-iso"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            if resp.status != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"Builder returned {resp.status}",
                )
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = ""
        raise HTTPException(
            status_code=502,
            detail=f"Builder error {e.code}: {err_body or str(e)}",
        )
    except urllib.error.URLError as e:
        raise HTTPException(status_code=502, detail=f"Cannot reach builder: {e.reason}")

    job_id = data.get("job_id")
    if not job_id:
        raise HTTPException(status_code=502, detail="Builder did not return job_id")

    builder_ws_url = base.replace("https://", "wss://").replace("http://", "ws://")
    return {
        "job_id": job_id,
        "builder_ws_url": f"{builder_ws_url}/api/build-iso/ws/{job_id}",
        "builder_http_url": base,
        "proxmox_version": proxmox_version,
    }


@app.post("/api/fetch-iso-from-builder/result")
def api_fetch_iso_from_builder_result(body: dict[str, Any] = Body(default_factory=dict)):
    """After build is done (via WebSocket), download the prepared ISO from builder and save to local ISOS_DIR. Source/base ISO stays in builder cache; only the autoinstall ISO is transferred. Body: job_id, builder_http_url, proxmox_version (optional), fqdn (optional, for unique filename)."""
    job_id = (body.get("job_id") or "").strip()
    builder_http_url = (body.get("builder_http_url") or body.get("builder_url") or "").strip().rstrip("/")
    if not job_id or not builder_http_url:
        raise HTTPException(status_code=400, detail="job_id and builder_http_url required")
    if not builder_http_url.startswith("http://") and not builder_http_url.startswith("https://"):
        raise HTTPException(status_code=400, detail="builder_http_url must be http:// or https://")

    proxmox_version = str(body.get("proxmox_version") or "9.1").strip()
    fqdn_raw = (body.get("fqdn") or "pve.local").strip() or "pve.local"
    fqdn_safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in fqdn_raw).strip("_") or "pve_local"
    filename = f"proxmox-ve_{proxmox_version}-1-{fqdn_safe}-auto-from-http.iso"
    url = f"{builder_http_url}/api/build-iso/result/{job_id}"
    out_path = Path(ISOS_DIR) / filename
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=900) as resp:
            if resp.status != 200:
                raise HTTPException(status_code=502, detail=f"Builder result returned {resp.status}")
            chunk_size = 1024 * 1024
            with open(out_path, "wb") as f:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = ""
        raise HTTPException(
            status_code=502,
            detail=f"Builder result error {e.code}: {err_body or str(e)}",
        )
    except urllib.error.URLError as e:
        raise HTTPException(status_code=502, detail=f"Cannot reach builder: {e.reason}")
    except OSError as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not out_path.is_file():
        raise HTTPException(status_code=500, detail="Failed to save ISO")
    return {
        "ok": True,
        "path": str(out_path),
        "filename": filename,
        "message": "ISO saved. Select it in Export and Start gadget.",
    }


@app.get("/api/isos/download/proxmox-versions")
def api_proxmox_versions():
    """List Proxmox versions available for download."""
    return {"versions": get_proxmox_versions()}


@app.post("/api/isos/download")
def api_start_download(payload: dict[str, Any] = Body(default_factory=dict)):
    """Start ISO download: body { \"url\": \"https://...\" } for direct URL, or { \"proxmox_version\": \"9.1\" } for official Proxmox ISO. Returns job_id to poll status."""
    url = payload.get("url") or None
    if isinstance(url, str):
        url = url.strip() or None
    pv = payload.get("proxmox_version") or None
    if isinstance(pv, str):
        pv = pv.strip() or None
    result = start_download(url=url, proxmox_version=pv)
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.get("/api/isos/download/status/{job_id}")
def api_download_status(job_id: str):
    """Get download job status (downloading, done, error)."""
    status = get_download_status(job_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return status


@app.websocket("/api/isos/download/ws/{job_id}")
async def ws_download_progress(websocket: WebSocket, job_id: str):
    """WebSocket: stream download progress for job_id. Sends JSON { status, progress_pct, ... }."""
    await websocket.accept()
    async with _ws_lock:
        _ws_connections.setdefault(job_id, []).append(websocket)
    try:
        # Send current status immediately
        status = get_download_status(job_id)
        if status:
            await websocket.send_json(
                {k: v for k, v in status.items() if not k.startswith("_")}
            )
        # Keep connection open; progress updates are pushed by _broadcast_download_progress
        while True:
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            except asyncio.TimeoutError:
                # Ping: send current status so client knows we're alive
                s = get_download_status(job_id)
                if s and s.get("status") in ("done", "error"):
                    break
                if s:
                    await websocket.send_json({k: v for k, v in s.items() if not k.startswith("_")})
            except WebSocketDisconnect:
                break
    finally:
        async with _ws_lock:
            if job_id in _ws_connections:
                _ws_connections[job_id] = [ws for ws in _ws_connections[job_id] if ws != websocket]
                if not _ws_connections[job_id]:
                    del _ws_connections[job_id]


@app.get("/api/export/status")
def api_export_status():
    """Export status: whether gadget is active (simplified: we don't probe configfs here)."""
    return {"exporting": False, "message": "Use start/stop to control"}


@app.get("/api/export/gadget-status")
def api_export_gadget_status():
    """Probe configfs/UDC: is gadget mode ready and is gadget currently active (server should see disk)."""
    return get_gadget_status()


@app.post("/api/export/start")
def api_export_start(
    backing_file: str,
    product: str | None = None,
    manufacturer: str | None = None,
    serial: str | None = None,
):
    """Start USB gadget with given backing file path. Optional product/manufacturer/serial set USB device name (visible in BIOS)."""
    if not backing_file or not backing_file.strip():
        raise HTTPException(status_code=400, detail="backing_file required")
    success, msg = start_gadget(
        backing_file.strip(),
        product=product.strip() if product else None,
        manufacturer=manufacturer.strip() if manufacturer else None,
        serial=serial.strip() if serial else None,
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/export/stop")
def api_export_stop():
    """Stop USB gadget."""
    success, msg = stop_gadget()
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/generate-answer")
def api_generate_answer(params: dict[str, Any] = Body(default_factory=dict)):
    """Generate Proxmox answer.toml from params. Returns TOML string. Also saves to export/answer.toml so GET/POST /answer.toml can serve it (for --fetch-from http)."""
    answer = profile_params_to_proxmox_answer(params)
    toml_str = emit_toml(answer)
    out_dir = Path(EXPORT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "answer.toml").write_text(toml_str, encoding="utf-8")
    return {"toml": toml_str}


@app.post("/api/prepare-export")
def api_prepare_export(
    iso_path: str,
    answer_toml: str,
):
    """Write answer TOML to a file and return path to use as backing file. Does NOT run prepare-iso (that needs proxmox-auto-install-assistant). For MVP we only write answer; full prepare-iso is host script."""
    out_dir = Path(EXPORT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    answer_path = out_dir / "answer.toml"
    answer_path.write_text(answer_toml, encoding="utf-8")
    return {"answer_path": str(answer_path), "iso_path": iso_path, "message": "Answer file written. Use prepare-iso.sh on host to build full ISO, or use raw ISO + answer as needed."}


@app.post("/api/prepare-iso")
def api_prepare_iso(body: dict[str, Any] = Body(default_factory=dict)):
    """Build an autoinstall ISO: source_iso (path in /data/isos) + answer_toml (or use saved /data/export/answer.toml). Runs prepare-iso script if INSTALL_APPLIANCE_PREPARE_ISO is set and available (e.g. on host with proxmox-auto-install-assistant). Returns 501 if script/tool not available."""
    source_iso = (body.get("source_iso") or "").strip()
    answer_toml = body.get("answer_toml") or ""
    if not source_iso:
        raise HTTPException(status_code=400, detail="source_iso required (e.g. /data/isos/proxmox-ve_9.1-1.iso)")
    path_src = Path(source_iso)
    if not path_src.is_file():
        raise HTTPException(status_code=400, detail=f"Source ISO not found: {path_src}")
    out_dir = Path(EXPORT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    answer_path = out_dir / "answer.toml"
    if answer_toml:
        answer_path.write_text(answer_toml, encoding="utf-8")
    elif not answer_path.is_file():
        raise HTTPException(status_code=400, detail="answer_toml required or save answer first via Generate answer.toml + Prepare export")
    if not PREPARE_ISO_SCRIPT.is_file():
        raise HTTPException(
            status_code=501,
            detail="prepare-iso script not available. Install proxmox-auto-install-assistant on host (amd64) or prepare the ISO on a PC and copy *-autoinstall.iso to this device (see README).",
        )
    out_path = Path(ISOS_DIR) / (path_src.stem + "-autoinstall.iso")
    try:
        subprocess.run(
            [str(PREPARE_ISO_SCRIPT), str(path_src), str(answer_path), str(ISOS_DIR)],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=e.stderr or str(e) or "prepare-iso failed")
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=500, detail="prepare-iso timed out")
    if not out_path.is_file():
        raise HTTPException(status_code=500, detail=f"Expected output not found: {out_path}")
    return {"ok": True, "prepared_iso": str(out_path), "message": "Autoinstall ISO ready. Select it in Export and Start gadget."}


@app.post("/api/prepare-iso-via-ssh")
def api_prepare_iso_via_ssh(body: dict[str, Any] = Body(default_factory=dict)):
    """Run proxmox-auto-install-assistant prepare-iso on a remote host via SSH. Body: ssh_host, ssh_user, ssh_password (or ssh_key_path), ssh_port (default 22), remote_source_iso (path on remote), remote_output_dir, answer_source ('http'|'baked'), answer_http_url (for http), answer_toml (for baked)."""
    ssh_host = (body.get("ssh_host") or "").strip()
    ssh_user = (body.get("ssh_user") or "").strip()
    ssh_password = (body.get("ssh_password") or "").strip() or None
    ssh_key_path = (body.get("ssh_key_path") or "").strip() or None
    ssh_port = int(body.get("ssh_port") or 22)
    remote_source_iso = (body.get("remote_source_iso") or "").strip()
    remote_output_dir = (body.get("remote_output_dir") or "").strip()
    answer_source = (body.get("answer_source") or "baked").strip().lower()
    answer_http_url = (body.get("answer_http_url") or "").strip() or None
    answer_toml = body.get("answer_toml") or ""

    if not ssh_host or not ssh_user:
        raise HTTPException(status_code=400, detail="ssh_host and ssh_user required")
    if not remote_source_iso or not remote_output_dir:
        raise HTTPException(status_code=400, detail="remote_source_iso and remote_output_dir required")
    if answer_source not in ("http", "baked"):
        raise HTTPException(status_code=400, detail="answer_source must be 'http' or 'baked'")
    if answer_source == "http" and not answer_http_url:
        raise HTTPException(status_code=400, detail="answer_http_url required for answer_source=http")
    if answer_source == "baked" and not (answer_toml or "").strip():
        raise HTTPException(status_code=400, detail="answer_toml required for answer_source=baked (generate in form first)")

    success, msg = run_prepare_iso_via_ssh(
        ssh_host=ssh_host,
        ssh_user=ssh_user,
        ssh_password=ssh_password,
        ssh_port=ssh_port,
        ssh_key_path=ssh_key_path,
        remote_source_iso=remote_source_iso,
        remote_output_dir=remote_output_dir,
        answer_source=answer_source,
        answer_http_url=answer_http_url,
        answer_toml=answer_toml.strip() or None,
    )
    if not success:
        raise HTTPException(status_code=500, detail=msg)
    return {"ok": True, "message": msg}


# Serve static UI (React build: index.html + /assets/*)
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.is_dir():
    if (STATIC_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(STATIC_DIR / "assets")), name="assets")
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    """Serve minimal web UI."""
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8") if (STATIC_DIR / "index.html").exists() else _fallback_html()
    return html


def _fallback_html() -> str:
    return """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Install Appliance</title></head>
<body>
<h1>Install Appliance</h1>
<p>API: <a href="/api/isos">/api/isos</a>, <a href="/api/profiles">/api/profiles</a>, /api/export/start, /api/export/stop</p>
<p>Minimal UI: put static files in src/install_appliance/static/</p>
</body>
</html>
"""
