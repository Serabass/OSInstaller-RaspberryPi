terraform {
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.0"
    }
  }
}

module "cache_nginx" {
  source     = "./cache-nginx"
  cache_port = 9090
  cache_host = "localhost"
}

module "proxmox" {
  depends_on      = [module.cache_nginx]
  source          = "./proxmox"
  proxmox_version = "9.1"
  iso_base_url = "http://localhost:9090"
  # Cache is started by Terraform (Docker provider) when applying module.cache_nginx.
  answer_file = {
    "global" = {
      keyboard      = "en-us"
      country       = "kz"
      fqdn          = "lenovo.local"
      mailto        = "root@pve.local"
      timezone      = "Asia/Aqtobe"
      root_password = "12345678"
    }
  }
}

output "answer_toml_content" {
  description = "Generated answer.toml for Proxmox automated install (see wiki)"
  value       = module.proxmox.answer_toml_content
}

output "cache_url" {
  description = "Proxmox ISO cache base URL (Terraform-managed container)"
  value       = module.cache_nginx.cache_url
}
