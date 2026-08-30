"""Dashboard expansion API tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from multiboot.dashboard.app import create_app
from multiboot.load import load_config
from multiboot.render.ipxe import render_menu_ipxe_text
from multiboot.store import ConfigStore

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "configs" / "lab.yaml"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    cfg_path = tmp_path / "multiboot.yaml"
    cfg_path.write_text(LAB.read_text(encoding="utf-8"), encoding="utf-8")
    store = ConfigStore(config_path=cfg_path, dist_path=tmp_path / "dist")
    return TestClient(create_app(store))


def test_clone_environment(client: TestClient) -> None:
    r = client.post("/api/v1/environments/shell/clone")
    assert r.status_code == 201
    assert r.json()["id"] == "shell-copy"
    ids = [e["id"] for e in client.get("/api/v1/environments").json() if e.get("id")]
    assert "shell-copy" in ids


def test_bulk_delete(client: TestClient) -> None:
    payload = {"type": "echo", "id": "bulk1", "label": "Bulk", "message": "x"}
    assert client.post("/api/v1/environments", json=payload).status_code == 201
    r = client.post("/api/v1/environments/bulk-delete", json={"ids": ["bulk1"]})
    assert r.status_code == 200
    ids = [e.get("id") for e in r.json()["entries"]]
    assert "bulk1" not in ids


def test_cannot_bulk_delete_default(client: TestClient) -> None:
    r = client.post("/api/v1/environments/bulk-delete", json={"ids": ["local"]})
    assert r.status_code == 400


def test_reorder_static_path(client: TestClient) -> None:
    entries = client.get("/api/v1/environments").json()
    keys = [e["key"] for e in entries]
    i, j = keys.index("local"), keys.index("shell")
    keys[i], keys[j] = keys[j], keys[i]
    r = client.put("/api/v1/environments/order", json={"ids": keys})
    assert r.status_code == 200
    new_keys = [e["key"] for e in r.json()]
    assert new_keys[i] == "shell"
    assert new_keys[j] == "local"


def test_templates_catalog(client: TestClient) -> None:
    r = client.get("/api/v1/templates")
    assert r.status_code == 200
    ids = [t["id"] for t in r.json()]
    assert "debian_preseed" in ids
    assert "winpe_wimboot" in ids


def test_preview_and_validate(client: TestClient) -> None:
    menu = client.get("/api/v1/preview/menu.ipxe")
    assert menu.status_code == 200
    assert menu.text.startswith("#!ipxe")
    assert "item local" in menu.text
    boot = client.get("/api/v1/preview/boot.ipxe")
    assert boot.status_code == 200
    dhcp = client.get("/api/v1/preview/dhcp")
    assert dhcp.status_code == 200
    assert "next_server" in dhcp.text
    sftp = client.get("/api/v1/preview/sftp")
    assert sftp.status_code == 200
    assert "chroot_directory" in sftp.text
    env = client.get("/api/v1/preview/environment/local")
    assert env.status_code == 200
    assert ":local" in env.text
    v = client.post("/api/v1/validate")
    assert v.status_code == 200
    assert v.json()["ok"] is True
    bad = client.post("/api/v1/validate", json={"version": 1})
    assert bad.json()["ok"] is False


def test_patch_enabled_skipped_in_preview(client: TestClient) -> None:
    r = client.patch("/api/v1/environments/debian12", json={"enabled": False})
    assert r.status_code == 200
    assert r.json()["enabled"] is False
    menu = client.get("/api/v1/preview/menu.ipxe").text
    assert "item debian12" not in menu
    assert ":debian12" not in menu


def test_set_default(client: TestClient) -> None:
    r = client.put("/api/v1/settings/menu/default", json={"default": "shell"})
    assert r.status_code == 200
    assert r.json()["menu"]["default"] == "shell"


def test_yaml_roundtrip_and_history(client: TestClient) -> None:
    raw = client.get("/api/v1/config/yaml")
    assert raw.status_code == 200
    assert "http_base_url" in raw.text
    hist0 = client.get("/api/v1/history").json()
    put = client.put("/api/v1/config/yaml", json={"yaml": raw.text})
    assert put.status_code == 200
    hist = client.get("/api/v1/history").json()
    assert len(hist) >= len(hist0)
    bad = client.put("/api/v1/config/yaml", json={"yaml": "version: 1\n"})
    assert bad.status_code == 422
    snap = hist[0]["id"]
    rest = client.post(f"/api/v1/history/{snap}/restore")
    assert rest.status_code == 200
    exp = client.get("/api/v1/config/export")
    assert exp.status_code == 200
    assert "attachment" in exp.headers.get("content-disposition", "")


def test_import_yaml(client: TestClient) -> None:
    text = client.get("/api/v1/config/yaml").text
    r = client.post("/api/v1/config/import?replace=true", content=text)
    assert r.status_code == 200


def test_deploy_gated(client: TestClient) -> None:
    r = client.post("/api/v1/deploy")
    assert r.status_code == 403
    dry = client.post("/api/v1/deploy/dry-run")
    assert dry.status_code == 200
    assert dry.json()["enabled"] is False


def test_deploy_apply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MULTIBOOT_ALLOW_DEPLOY", "1")
    cfg_path = tmp_path / "multiboot.yaml"
    cfg_path.write_text(LAB.read_text(encoding="utf-8"), encoding="utf-8")
    dest = tmp_path / "etc" / "dhcp.yaml"
    store = ConfigStore(config_path=cfg_path, dist_path=tmp_path / "dist")
    app = create_app(store)
    c = TestClient(app)
    c.put(
        "/api/v1/settings/general",
        json={"tftp_chain_boot": True, "deploy": {"dhcp": str(dest)}},
    )
    c.post("/api/v1/render")
    r = c.post("/api/v1/deploy")
    assert r.status_code == 200
    assert dest.is_file()


def test_meta_overview(client: TestClient) -> None:
    meta = client.get("/api/v1/meta")
    assert meta.status_code == 200
    body = meta.json()
    assert "version" in body
    assert "feature_flags" in body
    ov = client.get("/api/v1/overview")
    assert ov.status_code == 200
    assert ov.json()["entry_count"] >= 1
    assert ov.json()["host_count"] >= 1


def test_hosts_crud(client: TestClient) -> None:
    hosts = client.get("/api/v1/hosts").json()
    assert any(h["id"] == "lab" for h in hosts)
    payload = {
        "id": "edge",
        "label": "Edge",
        "address": "10.0.0.9",
        "local": True,
        "daemons": {"dhcp": False, "tftp": True, "http": True, "sftp": False},
    }
    r = client.post("/api/v1/hosts", json=payload)
    assert r.status_code == 201
    assert client.post("/api/v1/hosts", json=payload).status_code == 400
    bad = client.post(
        "/api/v1/hosts",
        json={"id": "bad", "label": "x", "address": "evil;host", "local": True},
    )
    assert bad.status_code == 422
    st = client.get("/api/v1/hosts/edge/status")
    assert st.status_code == 200
    assert st.json()["id"] == "edge"
    assert st.json()["local"] is True
    assert client.delete("/api/v1/hosts/edge").status_code == 204
    assert client.get("/api/v1/hosts/edge/status").status_code == 404


def test_sftp_settings_toggle(client: TestClient) -> None:
    got = client.get("/api/v1/settings/sftp")
    assert got.status_code == 200
    assert got.json()["username"] == "netboot"
    off = client.put("/api/v1/settings/sftp", content="null", headers={"Content-Type": "application/json"})
    assert off.status_code == 200
    assert client.get("/api/v1/settings/sftp").json() is None
    on = client.put(
        "/api/v1/settings/sftp",
        json={
            "listen_address": "0.0.0.0",
            "listen_port": 21,
            "chroot_directory": "/srv/http/netboot",
            "username": "netboot",
        },
    )
    assert on.status_code == 200
    assert on.json()["sftp"]["chroot_directory"] == "/srv/http/netboot"


def test_html_pages(client: TestClient) -> None:
    for path in (
        "/",
        "/environments",
        "/environments/new",
        "/environments/new?template=debian_preseed",
        "/settings",
        "/preview",
        "/config",
        "/assets",
        "/unattended",
        "/render",
        "/deploy",
        "/status",
        "/fleet",
    ):
        r = client.get(path)
        assert r.status_code == 200, path


def test_assets_tree_and_checksum(tmp_path: Path) -> None:
    cfg_path = tmp_path / "multiboot.yaml"
    cfg_path.write_text(LAB.read_text(encoding="utf-8"), encoding="utf-8")
    store = ConfigStore(config_path=cfg_path, dist_path=tmp_path / "dist")
    c = TestClient(create_app(store))
    doc = tmp_path / "http"
    netboot = doc / "netboot" / "assets" / "debian"
    netboot.mkdir(parents=True)
    (netboot / "vmlinuz").write_bytes(b"kernel")
    c.put(
        "/api/v1/settings/http",
        json={
            "document_root": str(doc),
            "listen": ["0.0.0.0:80"],
            "directory_listing": False,
            "range_requests": True,
            "index_files": [],
        },
    )
    tree = c.get("/api/v1/assets/tree")
    assert tree.status_code == 200
    paths = [i["path"] for i in tree.json()]
    assert "assets/debian/vmlinuz" in paths
    chk = c.get("/api/v1/assets/checksum", params={"path": "assets/debian/vmlinuz"})
    assert chk.status_code == 200
    assert len(chk.json()["sha256"]) == 64
    bad = c.get("/api/v1/assets/checksum", params={"path": "../secret"})
    assert bad.status_code == 400


def test_unattended_editor(tmp_path: Path) -> None:
    cfg_path = tmp_path / "multiboot.yaml"
    cfg_path.write_text(LAB.read_text(encoding="utf-8"), encoding="utf-8")
    store = ConfigStore(config_path=cfg_path, dist_path=tmp_path / "dist")
    c = TestClient(create_app(store))
    doc = tmp_path / "http"
    c.put(
        "/api/v1/settings/http",
        json={
            "document_root": str(doc),
            "listen": ["0.0.0.0:80"],
            "directory_listing": False,
            "range_requests": True,
            "index_files": [],
        },
    )
    put = c.put(
        "/api/v1/unattended/preseed/debian.cfg",
        json={"content": "d-i mirror/country string US\n"},
    )
    assert put.status_code == 200
    got = c.get("/api/v1/unattended/preseed/debian.cfg")
    assert got.status_code == 200
    assert "mirror/country" in got.json()["content"]
    trav = c.put(
        "/api/v1/unattended/%2e%2e/x.cfg",
        json={"content": "nope"},
    )
    assert trav.status_code in (400, 404, 422)


def test_enabled_false_skipped_in_render(tmp_path: Path) -> None:
    yaml = """
version: 1
network:
  http_base_url: http://10.0.0.1/netboot
http: null
tftp_chain_boot: false
menu:
  title: T
  default: a
  entries:
    - type: local
      id: a
      label: Local
    - type: echo
      id: hidden
      label: Hidden
      message: "no"
      enabled: false
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml)
    cfg = load_config(p)
    menu = render_menu_ipxe_text(cfg)
    assert "item a" in menu
    assert "item hidden" not in menu
    assert ":hidden" not in menu
