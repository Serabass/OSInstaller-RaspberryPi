# Data schemas

## Install profile

One file per profile in `profiles/` (YAML or JSON). Example fields:

- `id` — unique id
- `name` — display name
- `family` — `proxmox` | `ubuntu` | `debian` | `rescue`
- `version` — optional
- `iso_id` — reference to ISO in catalog
- `params` — key-value for the family (e.g. for Proxmox: hostname, network, disks, root_password, etc.)

Proxmox-specific params map to answer.toml sections; see Proxmox docs and `config/example.answer.toml`.

## ISO metadata

Stored as catalog file (e.g. `isos.yaml`) or per-ISO metadata:

- `id`, `name`, `family`, `version`
- `url` — download URL
- `checksum_type` (e.g. sha256), `checksum_value`
- `size`, `local_path`, `fetched_at`

## Proxmox answer.toml mapping

Profile params → answer.toml sections (see [Proxmox Automated Installation](https://pve.proxmox.com/wiki/Automated_Installation#Answer_File_Format)). Example mapping:

- `params.root_password` or `params.root_password_hashed` → `[global]`
- `params.network` (e.g. source, interface) → `[network]`
- `params.disk_list` / `params.filesystem` → `[disk-setup]`
- `params.fqdn`, `params.timezone`, `params.keyboard`, `params.country`, `params.mailto` → `[global]`

Generator in `src/generators/proxmox/` produces a valid answer.toml from profile params; validation via `proxmox-auto-install-assistant validate-answer` when available.
