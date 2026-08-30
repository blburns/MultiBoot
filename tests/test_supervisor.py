import pytest

from multi_netboot.daemons.bundles import current_platform, fetch_daemons, load_manifest
from multi_netboot.daemons.generate import render_dhcp_text, render_topology_b_notes, write_daemon_configs
from multi_netboot.daemons.supervisor import CONTROL_ENV, ControlGated, Supervisor
from multi_netboot.render import render_site


def test_topology_a_emits_dhcp(lab_site, tmp_path):
    text = render_dhcp_text(lab_site)
    assert text is not None
    assert "next_server: 192.168.50.10" in text
    assert "option: 93" in text
    written = write_daemon_configs(lab_site, tmp_path)
    assert "dhcp" in written
    assert "tftp" in written
    assert "http" in written
    assert "upload" not in written


def test_topology_b_skips_dhcp_server(dc1_site, tmp_path):
    assert render_dhcp_text(dc1_site) is None
    notes = render_topology_b_notes(dc1_site)
    assert "do not run simple-dhcpd" in notes
    written = write_daemon_configs(dc1_site, tmp_path)
    assert "dhcp_notes" in written
    assert "upload" in written
    http = written["http"].read_text(encoding="utf-8")
    assert "range_requests: true" in http


def test_supervisor_dry_run_does_not_spawn(lab_site, tmp_path):
    write_daemon_configs(lab_site, tmp_path)
    sup = Supervisor(lab_site, tmp_path)
    states = sup.start(dry_run=True)
    names = {s.name for s in states}
    assert "simple-dhcpd" in names
    assert "simple-tftpd" in names
    assert "simple-httpd" in names
    assert all(s.note == "dry-run" or not s.cmd for s in states)
    assert sup._procs == {}


def test_supervisor_start_gated(lab_site, tmp_path, monkeypatch):
    monkeypatch.delenv(CONTROL_ENV, raising=False)
    sup = Supervisor(lab_site, tmp_path)
    with pytest.raises(ControlGated):
        sup.start()


def test_render_site_tree(lab_site, tmp_path):
    written = render_site(lab_site, tmp_path, who="test")
    assert (tmp_path / "http-root" / "netboot" / "menu.ipxe").is_file()
    assert (tmp_path / "http-root" / "netboot" / "unattended" / "debian-12-amd64" / "preseed.cfg").is_file()
    assert (tmp_path / "tftp-root" / "boot.ipxe").is_file()
    assert "chain http://192.168.50.10/netboot/boot.ipxe" in (
        tmp_path / "tftp-root" / "boot.ipxe"
    ).read_text(encoding="utf-8")
    assert "manifest" in written


def test_bundles_fetch_dry_run():
    manifest = load_manifest()
    plat = current_platform()
    if plat not in manifest.platforms:
        pytest.skip(f"platform {plat} not in manifest")
    lines = fetch_daemons(manifest, plat, dry_run=True)
    assert any("simple-dhcpd" in line for line in lines)
