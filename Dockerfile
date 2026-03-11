# Multi-stage: [0] build React frontend, [1] run backend + serve frontend
FROM node:20-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim AS backend
WORKDIR /app
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
COPY config/ ./config/
COPY scripts/ ./scripts/
RUN chmod +x /app/scripts/gadget-start.sh /app/scripts/gadget-stop.sh
# Copy React build into backend static (index.html + assets/)
RUN mkdir -p src/install_appliance/static
COPY --from=frontend /app/frontend/dist/index.html src/install_appliance/static/
COPY --from=frontend /app/frontend/dist/assets src/install_appliance/static/assets

ENV INSTALL_APPLIANCE_DATA=/data
ENV INSTALL_APPLIANCE_HOST=0.0.0.0
ENV INSTALL_APPLIANCE_PORT=8080
ENV PYTHONPATH=/app/src
EXPOSE 8080
VOLUME /data
CMD ["python", "-m", "uvicorn", "install_appliance.main:app", "--host", "0.0.0.0", "--port", "8080"]
