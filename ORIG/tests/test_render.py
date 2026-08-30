"""Smoke tests for render pipeline."""

from __future__ import annotations

from pathlib import Path

from multiboot.load import load_config
from multiboot.render.all import render_all
from multiboot.render.ipxe import _escape_ipxe_cmdline, entry_action_block

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "multiboot" / "data" / "multiboot.example.yaml"
LAB = ROOT / "configs" / "lab.yaml"
MIXED = ROOT / "configs" / "mixed-install.yaml"
TOPO_B = ROOT / "configs" / "topology-b.yaml"


def test_load_example() -> None:
    cfg = load_config(EXAMPLE)
    assert cfg.network.http_base_url == "http://192.168.50.10/netboot"
    assert cfg.menu.default == "local"


def test_render_all(tmp_path: Path) -> None:
    cfg = load_config(EXAMPLE)
    render_all(cfg, tmp_path)
    boot = (tmp_path / "http" / "netboot" / "boot.ipxe").read_text()
    assert "chain ${netboot_root}/menu.ipxe" in boot
    menu = (tmp_path / "http" / "netboot" / "menu.ipxe").read_text()
    assert ":local" in menu
    assert "exit" in menu
    dhcp = (tmp_path / "dhcp" / "multiboot-dhcp.yaml").read_text()
    assert "next_server: \"192.168.50.10\"" in dhcp
    assert "code: 66" in dhcp
    assert "code: 67" in dhcp
    assert "undionly.kpxe" in dhcp
    assert "ipxe.efi" in dhcp
    assert "option: 93" in dhcp
    assert "#   next_server:" not in dhcp
    assert (tmp_path / "tftp" / "multiboot-tftpd.json").is_file()
    sftp = (tmp_path / "sftp" / "multiboot-sftpd.yaml").read_text()
    assert "chroot_directory: /srv/http/netboot" in sftp
    assert "username: netboot" in sftp
    httpd = (tmp_path / "http" / "multiboot-httpd.yaml").read_text()
    assert "document_root:" in httpd
    assert "range_requests: true" in httpd
    assert "directory_listing: false" in httpd
    tftp_boot = (tmp_path / "tftp-root" / "boot.ipxe").read_text()
    assert "chain http://192.168.50.10/netboot/boot.ipxe" in tftp_boot


def test_render_minimal_menu(tmp_path: Path) -> None:
    yaml = """
version: 1
network:
  http_base_url: http://10.0.0.1/netboot
tftp_chain_boot: false
menu:
  title: T
  default: a
  entries:
    - type: local
      id: a
      label: A
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml)
    cfg = load_config(p)
    render_all(cfg, tmp_path / "out")
    assert not (tmp_path / "out" / "dhcp").exists()
    assert not (tmp_path / "out" / "tftp-root").exists()
    assert (tmp_path / "out" / "http" / "multiboot-httpd.yaml").is_file()


def test_http_null_skips_httpd_yaml(tmp_path: Path) -> None:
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
      label: A
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml)
    cfg = load_config(p)
    assert cfg.http is None
    render_all(cfg, tmp_path / "out")
    assert not (tmp_path / "out" / "http" / "multiboot-httpd.yaml").exists()
    assert (tmp_path / "out" / "http" / "netboot" / "boot.ipxe").is_file()


def test_lab_config_renders(tmp_path: Path) -> None:
    cfg = load_config(LAB)
    assert any(getattr(e, "id", None) == "debian12" for e in cfg.menu.entries)
    assert any(getattr(e, "id", None) == "clonezilla" for e in cfg.menu.entries)
    render_all(cfg, tmp_path)
    menu = (tmp_path / "http" / "netboot" / "menu.ipxe").read_text()
    assert ":debian12" in menu
    assert "assets/debian/vmlinuz" in menu
    assert ":clonezilla" in menu


def test_mixed_install_wimboot(tmp_path: Path) -> None:
    cfg = load_config(MIXED)
    ids = [getattr(e, "id", None) for e in cfg.menu.entries]
    assert "winpe" in ids
    assert "ubuntu2404" in ids
    assert "rocky9" in ids
    render_all(cfg, tmp_path)
    menu = (tmp_path / "http" / "netboot" / "menu.ipxe").read_text()
    assert "kernel http://192.168.50.10/netboot/assets/winpe/wimboot" in menu
    assert "initrd http://192.168.50.10/netboot/assets/winpe/BCD BCD" in menu
    assert "boot.sdi boot.sdi" in menu
    assert "boot.wim boot.wim" in menu
    assert r"ds=nocloud-net\;s=" in menu


def test_topology_b_skips_dhcp(tmp_path: Path) -> None:
    cfg = load_config(TOPO_B)
    assert cfg.dhcp is None
    render_all(cfg, tmp_path)
    assert not (tmp_path / "dhcp").exists()
    assert (tmp_path / "http" / "netboot" / "menu.ipxe").is_file()
    assert (tmp_path / "tftp" / "multiboot-tftpd.json").is_file()


def test_wimboot_entry_action() -> None:
    cfg = load_config(MIXED)
    entry = {
        "type": "wimboot",
        "id": "winpe",
        "wimboot": "assets/winpe/wimboot",
        "bcd": "assets/winpe/BCD",
        "bootsdi": "assets/winpe/boot.sdi",
        "bootwim": "assets/winpe/boot.wim",
        "bootmgr": "assets/winpe/bootmgr",
        "bootmgr_efi": "assets/winpe/bootmgr.efi",
    }
    block = entry_action_block(cfg, entry)
    assert "bootmgr bootmgr" in block
    assert "bootmgr.efi" in block


def test_escape_ipxe_cmdline() -> None:
    assert _escape_ipxe_cmdline("ds=nocloud-net;s=http://x/") == r"ds=nocloud-net\;s=http://x/"


def test_pxe_arch_rules_default() -> None:
    cfg = load_config(LAB)
    assert cfg.dhcp is not None
    assert cfg.dhcp.pxe is not None
    names = [r.name for r in cfg.dhcp.pxe.arch_rules or []]
    assert names == ["bios", "uefi_x64"]


def test_sftp_omitted_skips_render(tmp_path: Path) -> None:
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
      label: A
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml)
    cfg = load_config(p)
    assert cfg.sftp is None
    render_all(cfg, tmp_path / "out")
    assert not (tmp_path / "out" / "sftp").exists()


def test_duplicate_host_ids_rejected(tmp_path: Path) -> None:
    yaml = """
version: 1
network:
  http_base_url: http://10.0.0.1/netboot
hosts:
  - id: lab
    label: A
    address: 10.0.0.1
    local: true
  - id: lab
    label: B
    address: 10.0.0.2
    local: true
menu:
  title: T
  default: a
  entries:
    - type: local
      id: a
      label: A
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml)
    try:
        load_config(p)
        raise AssertionError("expected validation error")
    except Exception as exc:
        assert "duplicate host id" in str(exc)
