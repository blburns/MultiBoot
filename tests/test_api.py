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
    assert client.get("/catalog").status_code == 200
    assert client.get("/profiles").status_code == 200
    assert client.get("/sites").status_code == 200
    assert client.get("/apply").status_code == 200
    assert client.get("/fleet").status_code == 200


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
