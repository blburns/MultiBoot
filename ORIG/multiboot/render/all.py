"""Render all outputs to a directory tree."""

from __future__ import annotations

from pathlib import Path

from multiboot.render.dhcp import render_dhcp
from multiboot.render.httpd import render_httpd
from multiboot.render.ipxe import render_boot_ipxe, render_menu_ipxe, render_tftp_chain
from multiboot.render.sftp import render_sftp
from multiboot.render.tftp import render_tftpd_json
from multiboot.schema import MultibootConfig


def render_all(cfg: MultibootConfig, output_dir: Path) -> None:
    output_dir = output_dir.resolve()
    http_netboot = output_dir / "http" / "netboot"
    http_netboot.mkdir(parents=True, exist_ok=True)

    render_boot_ipxe(cfg, http_netboot / "boot.ipxe")
    render_menu_ipxe(cfg, http_netboot / "menu.ipxe")
    if cfg.http is not None:
        render_httpd(cfg, output_dir / "http" / "multiboot-httpd.yaml")

    if cfg.dhcp:
        dhcp_dir = output_dir / "dhcp"
        dhcp_dir.mkdir(parents=True, exist_ok=True)
        render_dhcp(cfg, dhcp_dir / "multiboot-dhcp.yaml")

    if cfg.tftp:
        tftp_dir = output_dir / "tftp"
        tftp_dir.mkdir(parents=True, exist_ok=True)
        render_tftpd_json(cfg, tftp_dir / "multiboot-tftpd.json")

    if cfg.sftp:
        sftp_dir = output_dir / "sftp"
        sftp_dir.mkdir(parents=True, exist_ok=True)
        render_sftp(cfg, sftp_dir / "multiboot-sftpd.yaml")

    if cfg.tftp_chain_boot:
        tftp_root = output_dir / "tftp-root"
        tftp_root.mkdir(parents=True, exist_ok=True)
        render_tftp_chain(cfg, tftp_root / "boot.ipxe")
