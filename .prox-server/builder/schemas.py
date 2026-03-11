"""Pydantic schemas for Proxmox answer.toml (builder only)."""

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
