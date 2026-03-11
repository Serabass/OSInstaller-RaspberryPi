# Convert answer_file to Proxmox TOML format (kebab-case per Automated Installation docs)
# https://pve.proxmox.com/wiki/Automated_Installation#Answer_File_Format_2
locals {
  global_raw = var.answer_file["global"]
  # Map snake_case -> kebab-case for [global]; PVE 9.0+ deprecates snake_case
  global_toml = {
    "keyboard"            = try(local.global_raw.keyboard, local.global_raw["keyboard"], null)
    "country"             = try(local.global_raw.country, local.global_raw["country"], null)
    "fqdn"                = try(local.global_raw.fqdn, local.global_raw["fqdn"], null)
    "mailto"              = try(local.global_raw.mailto, local.global_raw["mailto"], null)
    "timezone"            = try(local.global_raw.timezone, local.global_raw["timezone"], null)
    "root-password"       = try(local.global_raw.root_password, local.global_raw["root-password"], local.global_raw["root_password"], null)
    "root-password-hashed" = try(local.global_raw.root_password_hashed, local.global_raw["root-password-hashed"], null)
    "root-ssh-keys"       = try(local.global_raw.root_ssh_keys, local.global_raw["root-ssh-keys"], null)
    "reboot-on-error"     = try(local.global_raw.reboot_on_error, local.global_raw["reboot-on-error"], null)
    "reboot-mode"         = try(local.global_raw.reboot_mode, local.global_raw["reboot-mode"], null)
  }
  global_toml_clean = { for k, v in local.global_toml : k => v if v != null }
  default_network  = { "network" = { "source" = "from-dhcp" } }
  default_disk     = { "disk-setup" = { "filesystem" = "ext4", "disk-list" = ["sda"] } }
  answer_toml_full = merge(
    { "global" = local.global_toml_clean },
    local.default_network,
    local.default_disk,
    { for k, v in var.answer_file : k => v if k != "global" }
  )
  answer_toml_content = provider::toml::encode(local.answer_toml_full)
}

resource "local_file" "answer_toml" {
  content         = local.answer_toml_content
  filename        = "${path.module}/.cache/answer.toml"
  file_permission = "0644"
}

output "answer_toml_content" {
  description = "Generated answer file content (TOML) for Proxmox automated installation"
  value       = local.answer_toml_content
}

output "answer_toml_path" {
  description = "Path to the generated answer.toml file"
  value       = local_file.answer_toml.filename
}
