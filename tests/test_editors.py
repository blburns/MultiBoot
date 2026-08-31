import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from multi_netboot.control.app import create_app
from multi_netboot.site import default_site, load_site


def _isolate(tmp_path, monkeypatch):
    catalogs = tmp_path / "catalogs"
    profiles = tmp_path / "profiles"
    sites = tmp_path / "sites"
    catalogs.mkdir()
    profiles.mkdir()
    sites.mkdir()
    mirrors = tmp_path / "mirrors.yaml"
    mirrors.write_text("mirrors: {}\n", encoding="utf-8")
    monkeypatch.setattr("multi_netboot.catalog.load.catalogs_dir", lambda: catalogs)
    monkeypatch.setattr("multi_netboot.profiles.profiles_dir", lambda: profiles)
    monkeypatch.setattr("multi_netboot.site.sites_dir", lambda: sites)
    monkeypatch.setattr("multi_netboot.mirrors.mirrors_path", lambda: mirrors)
    monkeypatch.setattr("multi_netboot.machines.site_dir", lambda sid, root=None: sites / sid)
    return catalogs, profiles, sites, mirrors


def test_catalog_create_update_delete(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    client = TestClient(create_app())
    body = {
        "vendor": "example",
        "label": "Example",
        "family": "tools",
        "mirror_key": "tools",
        "menu_order": 90,
        "releases": [],
    }
    created = client.post("/api/v1/catalog", json=body)
    assert created.status_code == 200, created.text
    assert created.json()["vendor"] == "example"
    body["label"] = "Example OS"
    updated = client.put("/api/v1/catalog/example", json=body)
    assert updated.status_code == 200
    assert updated.json()["label"] == "Example OS"
    listed = client.get("/api/v1/catalog").json()
    assert listed["vendors"][0]["vendor"] == "example"
    deleted = client.delete("/api/v1/catalog/example")
    assert deleted.status_code == 200
    assert client.get("/api/v1/catalog/example").status_code == 404


def test_cannot_delete_vendor_in_use():
    client = TestClient(create_app())
    denied = client.delete("/api/v1/catalog/debian")
    assert denied.status_code == 409


def test_mirror_and_profile_and_site_crud(tmp_path, monkeypatch):
    _catalogs, profiles, sites, _mirrors = _isolate(tmp_path, monkeypatch)
    src_profiles = Path(__file__).resolve().parents[1] / "data" / "profiles"
    for name in src_profiles.iterdir():
        shutil.copy(name, profiles / name.name)
    client = TestClient(create_app())

    put_m = client.put(
        "/api/v1/mirrors/lab-cache",
        json={"url": "http://192.168.50.10/mirrors/debian", "type": "http_tree"},
    )
    assert put_m.status_code == 200, put_m.text
    assert "lab-cache" in client.get("/api/v1/mirrors").json()

    created = client.post(
        "/api/v1/sites",
        json={
            "id": "edge",
            "label": "Edge",
            "topology": "A",
            "http_base_url": "http://10.1.1.10/netboot",
            "next_server": "10.1.1.10",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["topology"] == "A"
    assert created.json()["dhcp"]["network"] == "10.1.1.0/24"
    html = client.get("/sites/edge")
    assert html.status_code == 200
    assert b"serves DHCP" in html.content
    assert b"Boot files URL" in html.content
    offers = client.get("/sites/edge?tab=offers")
    assert offers.status_code == 200
    assert b"What PXE offers" in offers.content

    inst = client.post(
        "/api/v1/sites/edge/profile-instances",
        json={"name": "debian-edge", "profile": "debian-preseed", "vars": {"hostname": "edge"}},
    )
    assert inst.status_code == 200, inst.text
    bound = client.put(
        "/api/v1/sites/edge/bindings",
        json={
            "bindings": [
                {
                    "vendor": "debian",
                    "release": "bookworm",
                    "arch": "amd64",
                    "variant": "netinst",
                    "instance": "debian-edge",
                }
            ]
        },
    )
    assert bound.status_code == 200, bound.text
    site = load_site("edge")
    assert site.profile_instances["debian-edge"].vars["hostname"] == "edge"

    overlay = site.model_dump(mode="json")
    overlay["label"] = "Edge VLAN"
    saved = client.put("/api/v1/sites/edge", json=overlay)
    assert saved.status_code == 200
    assert load_site("edge").label == "Edge VLAN"

    blocked = client.delete("/api/v1/sites/edge/profile-instances/debian-edge")
    assert blocked.status_code == 409
    client.put("/api/v1/sites/edge/bindings", json={"bindings": []})
    gone = client.delete("/api/v1/sites/edge/profile-instances/debian-edge")
    assert gone.status_code == 200

    prof = client.post(
        "/api/v1/profiles",
        json={
            "id": "tiny-preseed",
            "family": "debian-preseed",
            "label": "Tiny",
            "outputs": [{"template": "tiny.cfg.j2", "filename": "preseed.cfg"}],
            "defaults": {"hostname": "tiny"},
            "templates": {"tiny.cfg.j2": "d-i netcfg/get_hostname string {{ hostname }}\n"},
        },
    )
    assert prof.status_code == 200, prof.text
    got = client.get("/api/v1/profiles/tiny-preseed").json()
    assert "tiny.cfg.j2" in got["templates"]
    deleted_p = client.delete("/api/v1/profiles/tiny-preseed")
    assert deleted_p.status_code == 200

    deleted_s = client.delete("/api/v1/sites/edge")
    assert deleted_s.status_code == 200
    assert not (sites / "edge" / "site.yaml").exists()


def test_default_site_topology_b():
    site = default_site(
        "x",
        topology="B",
        http_base_url="http://1.2.3.4/netboot",
        next_server="1.2.3.4",
    )
    assert site.topology == "B"
    assert site.dhcp is None
    assert site.agents[0].daemons.dhcp is False
