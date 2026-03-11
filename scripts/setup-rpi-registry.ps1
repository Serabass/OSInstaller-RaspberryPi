# Setup RPi: add reg.home.local as insecure registry, then build/push/run.
# Run from project root. Requires: WSL with sshpass, RPi at 192.168.88.251, user a / pass a.
$rpi = "a@192.168.88.251"
$ssh = "wsl sshpass -p a ssh -o StrictHostKeyChecking=no $rpi"

# Create daemon.json with insecure-registries if missing
$daemonJson = '{"insecure-registries":["reg.home.local"]}'
Write-Host "Setting insecure-registries on RPi..."
& wsl bash -c "sshpass -p a ssh -o StrictHostKeyChecking=no $rpi 'echo a | sudo -S mkdir -p /etc/docker; echo ''$daemonJson'' | sudo tee /etc/docker/daemon.json; echo a | sudo -S systemctl restart docker; sleep 3'"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Build, push, run on RPi
$proj = "/home/a/install-appliance-src"
Write-Host "Building on RPi (arm64)..."
& wsl bash -c "sshpass -p a ssh -o StrictHostKeyChecking=no $rpi `"cd $proj && echo a | sudo -S docker build -t reg.home.local/install-appliance:latest .`""
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Pushing to reg.home.local..."
& wsl bash -c "sshpass -p a ssh -o StrictHostKeyChecking=no $rpi `"echo a | sudo -S docker push reg.home.local/install-appliance:latest`""
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Stopping old container (if any)..."
& wsl bash -c "sshpass -p a ssh -o StrictHostKeyChecking=no $rpi `"echo a | sudo -S docker stop install-appliance 2>/dev/null; echo a | sudo -S docker rm install-appliance 2>/dev/null; true`""
Write-Host "Starting container..."
& wsl bash -c "sshpass -p a ssh -o StrictHostKeyChecking=no $rpi `"echo a | sudo -S docker run -d --name install-appliance --restart unless-stopped -p 80:8080 -e INSTALL_APPLIANCE_DATA=/data -e INSTALL_APPLIANCE_HOST=0.0.0.0 -e INSTALL_APPLIANCE_PORT=8080 -v install-appliance-data:/data reg.home.local/install-appliance:latest`""
Write-Host "Done. UI: http://192.168.88.251:80"
