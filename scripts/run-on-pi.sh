#!/bin/bash
# Start Install Appliance on RPi (run from install-appliance dir)
export PYTHONPATH=/home/a/install-appliance/src
export INSTALL_APPLIANCE_DATA=/home/a/install-appliance/data
export INSTALL_APPLIANCE_PORT=8080
mkdir -p "$INSTALL_APPLIANCE_DATA"/{isos,profiles,export,cache}
exec .venv/bin/uvicorn install_appliance.main:app --host 0.0.0.0 --port 8080
