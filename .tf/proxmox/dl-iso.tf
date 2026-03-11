locals {
  proxmox_iso_base  = coalesce(var.iso_base_url, "https://download.proxmox.com")
  proxmox_iso_url  = "${local.proxmox_iso_base}/iso/proxmox-ve_${var.proxmox_version}-1.iso"
  proxmox_iso_path = "${path.module}\\.cache\\proxmox-ve_${var.proxmox_version}-1.iso"
}

resource "null_resource" "download_iso" {
  provisioner "local-exec" {
    interpreter = ["powershell", "-NoProfile", "-Command"]
    command     = <<EOT
    $dir = Split-Path -Parent '${local.proxmox_iso_path}'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    if (-not (Test-Path -LiteralPath '${local.proxmox_iso_path}' -PathType Leaf)) {
      curl.exe -L -k -o '${local.proxmox_iso_path}' '${local.proxmox_iso_url}'
    }
    EOT
  }
}
