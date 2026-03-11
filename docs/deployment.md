# Deployment strategy

MVP options (choose one):

- **A — Native:** Host layer and app layer both as systemd units on the host. Simplest; no containers.
- **B — Docker Compose:** Host layer on systemd; app layer (API + UI) in Docker Compose. Port 80 forwarded from host to container.
- **C — Podman Compose:** Same as B but with Podman (supports rootless).

K3s is not part of MVP.

## Minimal host layer (all options)

- `install-appliance-gadget.service` — optional; can be triggered by script or by app via sudo/socket. Runs `gadget-start.sh` / `gadget-stop.sh` with the backing file path (e.g. from env or from a state file written by app).
- Storage mount: optional unit or udev rule to mount USB SSD at a fixed path; app and scripts use that path for isos/profiles/export.
- Kiosk: optional unit to start a fullscreen browser to `http://localhost:80` (for local touch screen).

## Minimal app layer

- **Native (A):** One unit `install-appliance.service` — runs FastAPI (e.g. `uvicorn`) bound to `0.0.0.0:80` (or 8080 with reverse proxy). Working directory and paths from env or config file.
- **Compose (B/C):** One service `app` — FastAPI + static files; port 80 mapped from host. Volumes: mount `/var/lib/install-appliance` from host. Export (gadget start/stop) is done by app calling a script on the host (e.g. via SSH or a small socket service on the host that runs the gadget script).

## Criteria for choice

- **Simplest start:** A (native).
- **Reproducible deploy / isolation:** B or C (Compose for app only).
- **Rootless:** C (Podman).

## Session 3 output

After Session 3, fill in here:

- Chosen option: A / B / C
- Exact list of systemd units and (if B/C) compose services
- How app triggers gadget start/stop (script path, socket, etc.)
