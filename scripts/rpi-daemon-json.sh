#!/bin/sh
# Run on RPi: create /etc/docker/daemon.json with insecure-registries
mkdir -p /etc/docker
printf '%s\n' '{"insecure-registries":["reg.home.local"]}' > /tmp/daemon.json
sudo mv /tmp/daemon.json /etc/docker/daemon.json
sudo systemctl restart docker
sleep 3
