from fastapi.testclient import TestClient

from multi_netboot.agent import create_agent
from multi_netboot.control.app import create_app
from multi_netboot.site import load_site


def test_control_health_and_catalog():
    client = TestClient(create_app())
    assert client.get("/api/v1/health").json()["ok"] is True
    cat = client.get("/api/v1/catalog").json()
    vendors = {v["vendor"] for v in cat["vendors"]}
    assert {"debian", "ubuntu", "rocky"} <= vendors
    html = client.get("/")
    assert html.status_code == 200
    assert b"Multi-Netboot" in html.content
    catalog_html = client.get("/catalog")
    assert catalog_html.status_code == 200
    assert b"Architectures" in catalog_html.content
    assert b"mn-catalog-card" in catalog_html.content
    assert b"Add operating system" in catalog_html.content
    assert b"nv-id" in catalog_html.content
    assert b"deb.debian.org" in catalog_html.content or b"debian-official" in catalog_html.content
    font = client.get("/static/webfonts/fa-solid-900.woff2")
    assert font.status_code == 200
    assert len(font.content) > 10000
    assert client.get("/templates").status_code == 200
    assert client.get("/profiles").status_code == 200
    assert client.get("/sites").status_code == 200
    sites_html = client.get("/sites")
    assert b"<table" in sites_html.content
    assert b"Create site" in sites_html.content
    hub = client.get("/sites/lab")
    assert hub.status_code == 200
    assert b"serves DHCP" in hub.content or b"Existing DHCP" in hub.content
    assert b"Boot files URL" in hub.content
    assert client.get("/sites/lab/edit").status_code == 200
    offers = client.get("/sites/lab?tab=offers")
    assert offers.status_code == 200
    assert b"What PXE offers" in offers.content
    apply_html = client.get("/apply")
    assert apply_html.status_code == 200
    assert b"Publish menu" in apply_html.content
    assert b"Ready" in apply_html.content
    fleet_html = client.get("/fleet")
    assert fleet_html.status_code == 200
    assert b"Publish menu" in fleet_html.content
    machines_html = client.get("/machines")
    assert machines_html.status_code == 200
    assert b"node-01" in machines_html.content
    assert b"<table" in machines_html.content
    assert b"PXE offer" in machines_html.content


def test_apply_does_not_restart_without_flag(monkeypatch):
    monkeypatch.delenv("MULTI_NETBOOT_ALLOW_CONTROL", raising=False)
    client = TestClient(create_app())
    resp = client.post("/api/v1/sites/lab/apply", json={"restart": False})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["restarted"] is False
    denied = client.post("/api/v1/sites/lab/apply", json={"restart": True})
    assert denied.status_code == 403


def test_daemon_control_api(monkeypatch):
    monkeypatch.delenv("MULTI_NETBOOT_ALLOW_CONTROL", raising=False)
    client = TestClient(create_app())
    status = client.get("/api/v1/sites/lab/daemons")
    assert status.status_code == 200
    names = {p["name"] for p in status.json()["processes"]}
    assert {"simple-dhcpd", "simple-tftpd", "simple-httpd"} <= names
    assert "simple-sftpd" not in names
    dry = client.post(
        "/api/v1/sites/lab/daemons/start",
        json={"names": ["simple-httpd"], "dry_run": True},
    )
    assert dry.status_code == 200, dry.text
    assert dry.json()["ok"] is True
    gated = client.post(
        "/api/v1/sites/lab/daemons/start",
        json={"names": ["simple-httpd"], "dry_run": False},
    )
    assert gated.status_code == 403
    bad = client.post(
        "/api/v1/sites/lab/daemons/start",
        json={"names": ["sshd"], "dry_run": True},
    )
    assert bad.status_code == 400


def test_agent_health_and_apply_without_control(monkeypatch, tmp_path):
    monkeypatch.delenv("MULTI_NETBOOT_ALLOW_CONTROL", raising=False)
    monkeypatch.delenv("MULTI_NETBOOT_TOKEN", raising=False)
    from multi_netboot import agent as agent_mod

    monkeypatch.setattr(agent_mod, "runtime_dir", lambda _sid: tmp_path / "runtime")
    site = load_site("lab")
    client = TestClient(create_agent(site))
    health = client.get("/health").json()
    assert health["site"] == "lab"
    assert health["topology"] == "A"
    applied = client.post("/apply").json()
    assert applied["ok"] is True
    assert applied["restarted"] is False
    assert (tmp_path / "runtime" / "http-root" / "netboot" / "menu.ipxe").is_file()
    daemons = client.get("/daemons").json()
    assert daemons["ok"] is True
    names = {p["name"] for p in daemons["processes"]}
    assert "simple-httpd" in names
    dry = client.post("/daemons/start", json={"names": ["simple-httpd"], "dry_run": True})
    assert dry.status_code == 200
    live = client.post("/daemons/start", json={"names": ["simple-httpd"], "dry_run": False})
    assert live.status_code == 403
