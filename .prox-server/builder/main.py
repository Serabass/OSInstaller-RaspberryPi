"""FastAPI app: POST /api/build-iso (returns job_id), WS /api/build-iso/ws/{job_id}, GET /api/build-iso/result/{job_id}."""

import asyncio
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import FastAPI, HTTPException, Body, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from builder.build_iso import build_iso, build_iso_http, warm_cache

app = FastAPI(title="prox-server builder", version="0.1.0")

_executor = ThreadPoolExecutor(max_workers=2)
_job_queues: dict[str, asyncio.Queue] = {}
_job_results: dict[str, dict] = {}


def _run_build_http(loop: asyncio.AbstractEventLoop, job_id: str, payload: dict[str, Any]) -> None:
    """Run in thread: build ISO and push progress to job queue."""
    def put(msg: dict) -> None:
        q = _job_queues.get(job_id)
        if q:
            loop.call_soon_threadsafe(q.put_nowait, msg)

    try:
        proxmox_version = str(payload.get("proxmox_version") or "9.1").strip()
        raspberry_ip = (payload.get("raspberry_ip") or "").strip()
        port = int(payload.get("raspberry_port") or 80)
        use_https = bool(payload.get("use_https"))

        if raspberry_ip:
            iso_path = build_iso_http(
                raspberry_ip, proxmox_version, port=port, use_https=use_https,
                progress_callback=lambda step, msg: put({"step": step, "message": msg}),
            )
        else:
            params = {k: v for k, v in payload.items() if k not in ("proxmox_version", "raspberry_port", "use_https")}
            put({"step": "started", "message": "Build started (baked mode)"})
            iso_path = build_iso(params, proxmox_version)
            put({"step": "done", "message": "ISO ready"})

        _job_results[job_id] = {"status": "done", "path": iso_path, "error": None}
        put({"status": "done", "path": str(iso_path)})
    except Exception as e:
        _job_results[job_id] = {"status": "error", "path": None, "error": str(e)}
        put({"status": "error", "detail": str(e)})


@app.post("/api/build-iso")
async def api_build_iso_start(body: dict[str, Any] = Body(default_factory=dict)):
    """
    Start build; returns job_id. Connect to WebSocket /api/build-iso/ws/{job_id} for progress.
    When status is 'done', GET /api/build-iso/result/{job_id} for the ISO file.
    """
    proxmox_version = str(body.get("proxmox_version") or "9.1").strip()
    if not proxmox_version or "." not in proxmox_version:
        raise HTTPException(status_code=400, detail="proxmox_version must be like 9.1")

    raspberry_ip = (body.get("raspberry_ip") or "").strip()
    if not raspberry_ip:
        params = {k: v for k, v in body.items() if k not in ("proxmox_version", "raspberry_port", "use_https")}
        if not params or (not params.get("fqdn") and not params.get("root_password")):
            raise HTTPException(
                status_code=400,
                detail="Provide raspberry_ip for http-fetch mode, or answer params (e.g. fqdn, root_password) for baked mode",
            )

    job_id = str(uuid.uuid4())
    _job_queues[job_id] = asyncio.Queue()
    _job_results[job_id] = {}

    loop = asyncio.get_running_loop()
    loop.run_in_executor(_executor, lambda: _run_build_http(loop, job_id, body))
    return {"job_id": job_id}


@app.websocket("/api/build-iso/ws/{job_id}")
async def ws_build_progress(websocket: WebSocket, job_id: str):
    """Stream build progress as JSON messages: { step, message } then { status: 'done'|'error', path?, detail? }."""
    await websocket.accept()
    q = _job_queues.get(job_id)
    if not q:
        await websocket.send_json({"status": "error", "detail": "Unknown job_id"})
        await websocket.close()
        return
    try:
        while True:
            try:
                msg = await asyncio.wait_for(q.get(), timeout=600.0)
            except asyncio.TimeoutError:
                await websocket.send_json({"step": "timeout", "message": "No progress"})
                continue
            await websocket.send_json(msg)
            if msg.get("status") in ("done", "error"):
                break
    except WebSocketDisconnect:
        pass
    finally:
        _job_queues.pop(job_id, None)


@app.get("/api/build-iso/result/{job_id}")
def api_build_iso_result(job_id: str):
    """Return the built ISO file when status is done."""
    res = _job_results.get(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    if res.get("status") == "error":
        raise HTTPException(
            status_code=500,
            detail=res.get("error") or "Build failed",
        )
    if res.get("status") != "done" or not res.get("path"):
        raise HTTPException(status_code=202, detail="Build not ready yet")
    path = res["path"]
    from pathlib import Path
    p = Path(path)
    if not p.is_file():
        raise HTTPException(status_code=404, detail="ISO file not found")
    return FileResponse(
        path=str(p),
        media_type="application/octet-stream",
        filename=p.name,
    )


@app.get("/api/build-iso/status/{job_id}")
def api_build_iso_status(job_id: str):
    """Lightweight poll: returns status without streaming the ISO. Use to wait then GET result when done."""
    res = _job_results.get(job_id)
    if not res:
        return {"status": "not_found"}
    if res.get("status") == "error":
        return {"status": "error", "error": res.get("error") or "Build failed"}
    if res.get("status") == "done" and res.get("path"):
        return {"status": "done"}
    return {"status": "building"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/warm-cache")
async def api_warm_cache(versions: str | None = None):
    """
    Trigger cache warm: request Proxmox base ISO(s) from the cache (nginx).
    Default: only latest version (9.1) for faster runs. Optional ?versions=9.1,9.0 to warm multiple.
    Call with long timeout for first run (MISS); subsequent runs are fast (HIT).
    """
    loop = asyncio.get_running_loop()
    to_warm = [v.strip() for v in versions.split(",") if v.strip()] if versions else None
    results = await loop.run_in_executor(_executor, lambda: warm_cache(to_warm))
    return {"status": "done", "results": results}
