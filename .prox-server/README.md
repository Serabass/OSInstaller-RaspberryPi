# prox-server

Standalone stack: **cache** (nginx proxy for Proxmox ISO) + **builder** (API that builds autoinstall ISO from answer params).

No Terraform. Run with Docker Compose. On Windows (e.g. 192.168.88.3) use `.\start.ps1` from `.prox-server`; builder uses nginx cache over internal network.

## Quick start

**Windows** (from `.prox-server`): run `.\start.ps1` — creates `data/cache`, `data/built`, `data/base`, then `docker compose up -d`. Builder URL for Pi: `http://<this-pc-ip>:8081`.

From repo root:

```bash
docker compose -f .prox-server/docker-compose.yml up -d
```

Or:

```bash
cd .prox-server && docker compose up -d
```

- Cache: http://localhost:9091 (first request to e.g. `/iso/proxmox-ve_9.1-1.iso` fetches from download.proxmox.com and caches; `X-Cache-Status: MISS` then `HIT`). Builder downloads base ISO via `CACHE_BASE_URL=http://cache` (internal Docker network).
- Builder API: http://localhost:8081

## Build ISO

```bash
curl -X POST http://localhost:8081/api/build-iso \
  -H "Content-Type: application/json" \
  -d '{"fqdn":"pve.local","root_password":"changeme","keyboard":"en-us","country":"us","timezone":"UTC"}' \
  --output proxmox-autoinstall.iso
```

Optional body field: `proxmox_version` (default `9.1`).

## Data

Data lives in `.prox-server/data/` (gitignored):

- `data/cache/` — nginx proxy cache for base ISOs (subdirs `d/00` … `f/ff` are pre-created for `levels=1:2` on Windows bind mount)
- `data/base/` — builder's local copies of base ISOs
- `data/built/` — built autoinstall ISOs (by cache key)
