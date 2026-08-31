import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from multi_netboot.assets import fetch_assets
from multi_netboot.control.app import create_app
from multi_netboot.daemons.generate import render_dhcp_text
from multi_netboot.machines import (
    Machine,
    MachineAssignment,
    deploy_machine,
    enlist_machine,
    load_machines,
    mac_hexhyp,
    normalize_mac,
    release_machine,
)
from multi_netboot.menu.compile import compile_menus
from multi_netboot.power import power_command
from multi_netboot.profiles import render_machine_unattended
from multi_netboot.site import load_site


def test_mac_helpers():
    assert normalize_mac("AA-BB-CC-DD-EE-01") == "aa:bb:cc:dd:ee:01"
    assert mac_hexhyp("aa:bb:cc:dd:ee:01") == "aa-bb-cc-dd-ee-01"


def test_lab_inventory_loads():
    rows = load_machines("lab")
    ids = {m.id for m in rows}
    assert {"node-01", "node-02"} <= ids
    assert all(m.status == "ready" for m in rows)


def test_boot_ipxe_tries_mac_then_menu(lab_site):
    text = compile_menus(lab_site).files["boot.ipxe"]
    assert "chain ${netboot_root}/by-mac/${mac:hexhyp}.ipxe || goto menu" in text
    assert "chain ${netboot_root}/menu.ipxe" in text
    compiled = compile_menus(lab_site, machines=load_machines("lab"))
    assert not any(k.startswith("by-mac/") for k in compiled.files)


def test_deploying_machine_gets_mac_script(lab_site):
    m = Machine(
        id="node-x",
        hostname="node-x",
        mac="aa:bb:cc:dd:ee:ff",
        status="ready",
        disk="/dev/sda",
    )
    deploy_machine(
        m,
        MachineAssignment(
            vendor="debian",
            release="bookworm",
            arch="amd64",
            variant="netinst",
            instance="debian-lab",
        ),
    )
    files = compile_menus(lab_site, machines=[m]).files
    rel = "by-mac/aa-bb-cc-dd-ee-ff.ipxe"
    assert rel in files
    assert "unattended/machines/node-x/preseed.cfg" in files[rel]
    assert files[rel].startswith("#!ipxe\n")
    unatt = render_machine_unattended(lab_site, m)
    preseed = unatt["unattended/machines/node-x/preseed.cfg"]
    assert "d-i netcfg/get_hostname string node-x" in preseed
    release_machine(m)
    files = compile_menus(lab_site, machines=[m]).files
    assert rel not in files


def test_deployed_machine_exits_to_local_disk(lab_site):
    m = Machine(
        id="node-y",
        hostname="node-y",
        mac="aa:bb:cc:dd:ee:aa",
        status="deployed",
    )
    files = compile_menus(lab_site, machines=[m]).files
    text = files["by-mac/aa-bb-cc-dd-ee-aa.ipxe"]
    assert "exit" in text
    assert "kernel" not in text


def test_dhcp_reservations_from_lab_machines(lab_site):
    text = render_dhcp_text(lab_site, machines=load_machines("lab"))
    assert text is not None
    assert "reservations:" in text
    assert "aa:bb:cc:dd:ee:01" in text
    assert "192.168.50.21" in text
    assert "is_static: true" in text


def test_enlist_rejects_duplicate_mac():
    rows: list[Machine] = []
    enlist_machine(rows, mac="aa:bb:cc:dd:ee:01", machine_id="n1", ready=True)
    try:
        enlist_machine(rows, mac="aa:bb:cc:dd:ee:01", machine_id="n2")
        raise AssertionError("expected duplicate MAC to fail")
    except ValueError as exc:
        assert "already enlisted" in str(exc)


def test_power_ipmi_dry_run_redacts_secret(lab_site):
    machine = next(m for m in load_machines("lab") if m.id == "node-02")
    result = power_command(
        machine,
        "cycle",
        secrets={"power": {"node-02": "super-secret-bmc"}},
        dry_run=True,
    )
    assert result["ok"] is True
    assert result["dry_run"] is True
    blob = str(result)
    assert "super-secret-bmc" not in blob
    assert "ipmitool" in result["cmd"]
    assert "192.168.50.221" in result["cmd"]


def test_assets_fetch_dry_run(lab_site, tmp_path):
    plans = fetch_assets(lab_site, tmp_path, dry_run=True, bound_only=True)
    assert plans
    assert all(p.status == "would-fetch" for p in plans)
    assert any(p.vendor == "debian" and p.kind == "kernel" for p in plans)
    assert any("debian-installer" in p.url for p in plans)
    assert not any(tmp_path.iterdir())


def test_machines_page_and_api_list():
    client = TestClient(create_app())
    html = client.get("/machines")
    assert html.status_code == 200
    assert b"node-01" in html.content
    assert b"Enlist" in html.content
    listed = client.get("/api/v1/sites/lab/machines").json()
    assert {m["id"] for m in listed["machines"]} >= {"node-01", "node-02"}


def test_enlist_deploy_release_api(tmp_path, monkeypatch):
    src = Path(__file__).resolve().parents[1] / "sites" / "lab" / "site.yaml"
    dest = tmp_path / "sites" / "lab"
    dest.mkdir(parents=True)
    shutil.copy(src, dest / "site.yaml")
    monkeypatch.setattr("multi_netboot.site.sites_dir", lambda: tmp_path / "sites")
    monkeypatch.setattr("multi_netboot.control.api.runtime_dir", lambda _sid: tmp_path / "runtime")
    client = TestClient(create_app())
    enlisted = client.post(
        "/api/v1/sites/lab/machines",
        json={
            "id": "node-99",
            "hostname": "node-99",
            "mac": "aa:bb:cc:dd:ee:99",
            "ipv4": "192.168.50.99",
            "ready": True,
        },
    )
    assert enlisted.status_code == 200, enlisted.text
    assert enlisted.json()["machine"]["status"] == "ready"
    deployed = client.post(
        "/api/v1/sites/lab/machines/node-99/deploy",
        json={
            "vendor": "debian",
            "release": "bookworm",
            "arch": "amd64",
            "variant": "netinst",
            "instance": "debian-lab",
        },
    )
    assert deployed.status_code == 200, deployed.text
    assert deployed.json()["machine"]["status"] == "deploying"
    boot = tmp_path / "runtime" / "http-root" / "netboot" / "by-mac" / "aa-bb-cc-dd-ee-99.ipxe"
    assert boot.is_file()
    assert "unattended/machines/node-99/preseed.cfg" in boot.read_text(encoding="utf-8")
    preseed = (
        tmp_path / "runtime" / "http-root" / "netboot" / "unattended" / "machines" / "node-99" / "preseed.cfg"
    )
    assert "node-99" in preseed.read_text(encoding="utf-8")
    dhcp = (tmp_path / "runtime" / "dhcp" / "multi-netboot-dhcp.yaml").read_text(encoding="utf-8")
    assert "192.168.50.99" in dhcp
    powered = client.post(
        "/api/v1/sites/lab/machines/node-99/power",
        json={"action": "cycle", "dry_run": True},
    )
    assert powered.status_code == 200
    assert powered.json()["ok"] is False
    released = client.post("/api/v1/sites/lab/machines/node-99/release")
    assert released.status_code == 200
    assert released.json()["machine"]["status"] == "ready"
    assert not boot.is_file()
    files = compile_menus(load_site("lab"), machines=load_machines("lab")).files
    assert "by-mac/aa-bb-cc-dd-ee-99.ipxe" not in files
