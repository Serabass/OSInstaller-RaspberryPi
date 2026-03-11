"""Integration test: API list ISOs returns array."""
import pytest
from fastapi.testclient import TestClient
from install_appliance.main import app

client = TestClient(app)


def test_list_isos_returns_list():
    r = client.get("/api/isos")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
