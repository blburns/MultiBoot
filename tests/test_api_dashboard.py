"""Dashboard API tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from multiboot.dashboard.app import create_app
from multiboot.store import ConfigStore

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "configs" / "lab.yaml"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    cfg_path = tmp_path / "multiboot.yaml"
    cfg_path.write_text(LAB.read_text(encoding="utf-8"), encoding="utf-8")
    dist = tmp_path / "dist"
    store = ConfigStore(config_path=cfg_path, dist_path=dist)
    app = create_app(store)
    return TestClient(app)


def test_get_config(client: TestClient) -> None:
    r = client.get("/api/v1/config")
    assert r.status_code == 200
    assert r.json()["menu"]["title"] == "MultiBoot lab"


def test_put_network(client: TestClient) -> None:
    r = client.put(
        "/api/v1/settings/network",
        json={"http_base_url": "http://10.0.0.5/netboot"},
    )
    assert r.status_code == 200
    assert client.get("/api/v1/settings/network").json()["http_base_url"] == "http://10.0.0.5/netboot"


def test_environment_crud(client: TestClient) -> None:
    payload = {
        "type": "linux",
        "id": "testos",
        "label": "Test OS",
        "kernel": "assets/test/vmlinuz",
        "initrd": "assets/test/initrd.gz",
        "cmdline": "quiet",
    }
    r = client.post("/api/v1/environments", json=payload)
    assert r.status_code == 201
    assert r.json()["id"] == "testos"

    r2 = client.put(
        "/api/v1/environments/testos",
        json={**payload, "label": "Test OS updated"},
    )
    assert r2.status_code == 200
    assert r2.json()["label"] == "Test OS updated"

    r3 = client.delete("/api/v1/environments/testos")
    assert r3.status_code == 204


def test_duplicate_id_rejected(client: TestClient) -> None:
    payload = {
        "type": "echo",
        "id": "local",
        "label": "dup",
        "message": "x",
    }
    r = client.post("/api/v1/environments", json=payload)
    assert r.status_code == 400


def test_render(client: TestClient) -> None:
    r = client.post("/api/v1/render")
    assert r.status_code == 200
    data = r.json()
    assert "files" in data
    assert any("menu.ipxe" in f for f in data["files"])


def test_assets_list(client: TestClient) -> None:
    r = client.get("/api/v1/assets")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_overview_html(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "MultiBoot lab" in r.text or "Overview" in r.text


def test_token_auth(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MULTIBOOT_TOKEN", "secret")
    cfg_path = tmp_path / "multiboot.yaml"
    cfg_path.write_text(LAB.read_text(encoding="utf-8"), encoding="utf-8")
    store = ConfigStore(config_path=cfg_path, dist_path=tmp_path / "dist")
    app = create_app(store)
    c = TestClient(app)
    assert c.get("/api/v1/config").status_code == 401
    assert c.get("/api/v1/config", headers={"X-Multiboot-Token": "secret"}).status_code == 200
