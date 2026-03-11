variable "proxmox_version" {
  description = "Version of Proxmox VE to download"
  type        = string
  default     = "9.1"

  validation {
    condition     = can(regex("^\\d+\\.\\d+$", var.proxmox_version))
    error_message = "proxmox_version must be in format MAJOR.MINOR (e.g. 9.1)."
  }
}

variable "answer_file" {
  description = "Answer file content (TOML-like map, e.g. { \"global\" = { ... } })"
  type        = map(any)

  validation {
    condition     = length(var.answer_file) > 0
    error_message = "answer_file cannot be empty."
  }

  validation {
    condition     = contains(keys(var.answer_file), "global")
    error_message = "answer_file must contain a \"global\" section."
  }
}

variable "iso_base_url" {
  description = "Optional base URL for ISO download (e.g. http://localhost:9090 when using .tf/cache-nginx). If null, uses https://download.proxmox.com"
  type        = string
  default     = null
}
