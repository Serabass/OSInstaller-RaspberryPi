"""Pydantic schemas for API and profile/ISO data."""

from typing import Any, Optional
from pydantic import BaseModel, Field


class ProxmoxGlobal(BaseModel):
    keyboard: str = "en-us"
    country: str = "us"
    fqdn: str = "pve.local"
    mailto: str = "root@localhost"
    timezone: str = "UTC"
    root_password: Optional[str] = Field(None, alias="root-password")
    root_password_hashed: Optional[str] = Field(None, alias="root-password-hashed")

    class Config:
        populate_by_name = True


class ProxmoxNetwork(BaseModel):
    source: str = "from-dhcp"


class ProxmoxDiskSetup(BaseModel):
    filesystem: str = "ext4"
    disk_list: list[str] = Field(default_factory=lambda: ["sda"], alias="disk-list")
    filter: Optional[str] = None

    class Config:
        populate_by_name = True


class ProxmoxAnswer(BaseModel):
    """Maps to Proxmox answer.toml structure."""
    global_section: ProxmoxGlobal = Field(default_factory=ProxmoxGlobal, alias="global")
    network: ProxmoxNetwork = Field(default_factory=ProxmoxNetwork)
    disk_setup: ProxmoxDiskSetup = Field(default_factory=ProxmoxDiskSetup, alias="disk-setup")

    class Config:
        populate_by_name = True


class InstallProfile(BaseModel):
    id: str
    name: str
    family: str = "proxmox"
    version: Optional[str] = None
    iso_id: Optional[str] = None
    params: dict[str, Any] = Field(default_factory=dict)


class ISOMetadata(BaseModel):
    id: str
    name: str
    family: str = "proxmox"
    version: Optional[str] = None
    url: Optional[str] = None
    checksum_type: str = "sha256"
    checksum_value: Optional[str] = None
    size: Optional[int] = None
    local_path: Optional[str] = None
    fetched_at: Optional[str] = None
