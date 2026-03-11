# Builder: Debian Bookworm + Proxmox repo + proxmox-auto-install-assistant + Python API
FROM debian:bookworm-slim

RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        ca-certificates \
        curl \
        python3 \
        python3-pip \
        python3-venv \
    && rm -rf /var/lib/apt/lists/*

# Proxmox repo (no-subscription) for proxmox-auto-install-assistant
RUN echo "deb [arch=amd64] http://download.proxmox.com/debian/pve bookworm pve-no-subscription" \
    > /etc/apt/sources.list.d/pve.list \
    && curl -fsSL -k https://download.proxmox.com/debian/proxmox-release-bookworm.gpg \
    -o /etc/apt/trusted.gpg.d/proxmox-release-bookworm.gpg \
    && apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        proxmox-auto-install-assistant \
        xorriso \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY builder/requirements.txt /app/requirements.txt
RUN python3 -m venv /app/venv \
    && /app/venv/bin/pip install --no-cache-dir -r requirements.txt
COPY builder/ /app/builder/

ENV PATH="/app/venv/bin:$PATH"
ENV PYTHONPATH=/app
ENV BUILT_DIR=/data/built
ENV BASE_DIR=/data/base
ENV CACHE_BASE_URL=http://cache
EXPOSE 8081
CMD ["uvicorn", "builder.main:app", "--host", "0.0.0.0", "--port", "8081"]
