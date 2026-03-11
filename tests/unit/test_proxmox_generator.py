"""Unit tests for Proxmox answer.toml generator."""

import pytest
from install_appliance.generators.proxmox import (
    profile_params_to_proxmox_answer,
    emit_toml,
)
from install_appliance.schemas import ProxmoxAnswer, ProxmoxGlobal, ProxmoxNetwork, ProxmoxDiskSetup


def test_empty_params_produces_valid_toml():
    answer = profile_params_to_proxmox_answer({})
    toml = emit_toml(answer)
    assert "[global]" in toml
    assert "[network]" in toml
    assert "[disk-setup]" in toml
    assert "root-password" in toml
    assert "from-dhcp" in toml
    assert 'disk-list = ["sda"]' in toml or "sda" in toml


def test_params_override_defaults():
    params = {
        "fqdn": "pve.mylab.local",
        "timezone": "Europe/Moscow",
        "root_password": "secret123",
        "disk_list": ["sda", "sdb"],
    }
    answer = profile_params_to_proxmox_answer(params)
    toml = emit_toml(answer)
    assert "pve.mylab.local" in toml
    assert "Europe/Moscow" in toml
    assert "secret123" in toml
    assert "sda" in toml and "sdb" in toml


def test_network_source():
    answer = profile_params_to_proxmox_answer({"network": {"source": "from-dhcp"}})
    assert answer.network.source == "from-dhcp"
    answer2 = profile_params_to_proxmox_answer({"network.source": "manual"})
    assert answer2.network.source == "manual"


def test_disk_list_string_converted_to_list():
    params = {"disk_list": "sda"}
    answer = profile_params_to_proxmox_answer(params)
    assert answer.disk_setup.disk_list == ["sda"]


def test_emit_toml_has_required_sections():
    answer = ProxmoxAnswer(
        global_section=ProxmoxGlobal(fqdn="test.local", root_password="x"),
        network=ProxmoxNetwork(source="from-dhcp"),
        disk_setup=ProxmoxDiskSetup(disk_list=["sda"]),
    )
    toml = emit_toml(answer)
    assert toml.startswith("#") or "[global]" in toml
    lines = toml.split("\n")
    section_headers = [l for l in lines if l.startswith("[")]
    assert "[global]" in section_headers
    assert "[network]" in section_headers
    assert "[disk-setup]" in section_headers
