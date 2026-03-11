resource "null_resource" "build_proxmox_iso" {
  depends_on = [null_resource.download_iso, local_file.answer_toml]

  # 1) Download ISO with cache (dl-iso.tf). 2) prepare-iso bakes answer into ISO (--fetch-from iso).
  # Run from .cache/prepare to avoid relying on $env:TEMP; then copy result to -autoinstall.iso.

  provisioner "local-exec" {
    command     = <<EOT
      $base = (Get-Location).Path
      $cacheDir = Join-Path $base "${path.module}\\.cache"
      $prepareDir = Join-Path $cacheDir "prepare"
      $ISOPath = Join-Path $cacheDir "proxmox-ve_${var.proxmox_version}-1.iso"
      $AnswerPath = Join-Path $cacheDir "answer.toml"
      $outIso = Join-Path $cacheDir "proxmox-ve_${var.proxmox_version}-1-autoinstall.iso"
      New-Item -ItemType Directory -Force -Path $prepareDir | Out-Null
      Copy-Item -Path $ISOPath -Destination (Join-Path $prepareDir (Split-Path -Leaf $ISOPath)) -Force
      Copy-Item -Path $AnswerPath -Destination (Join-Path $prepareDir "answer.toml") -Force
      $absPrepare = [System.IO.Path]::GetFullPath($prepareDir)
      $drive = $absPrepare.Substring(0,1).ToLower()
      $wslPath = "/mnt/$drive" + ($absPrepare.Substring(2) -replace '\\','/')
      wsl bash -c "cd '$wslPath' && proxmox-auto-install-assistant prepare-iso './proxmox-ve_${var.proxmox_version}-1.iso' --fetch-from iso --answer-file './answer.toml'"
      $preparedName = "proxmox-ve_${var.proxmox_version}-1-auto-from-iso.iso"
      $prepared = Join-Path $prepareDir $preparedName
      if (-not (Test-Path $prepared)) { $prepared = Get-ChildItem -Path $prepareDir -Filter "*.iso" | Sort-Object LastWriteTime -Descending | Select-Object -First 1 -ExpandProperty FullName }
      if ($prepared -and (Test-Path $prepared)) { Copy-Item -Path $prepared -Destination $outIso -Force }
    EOT
    interpreter = ["powershell", "-NoProfile", "-Command"]
  }
}
