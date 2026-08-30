"""In-memory preview of generated netboot artifacts."""

from __future__ import annotations

from multiboot.dashboard.environments import find_entry_index
from multiboot.render.dhcp import render_dhcp_text
from multiboot.render.ipxe import (
    entry_action_block,
    render_boot_ipxe_text,
    render_menu_ipxe_text,
)
from multiboot.schema import GapEntry, MultibootConfig


def preview_boot(cfg: MultibootConfig) -> str:
    return render_boot_ipxe_text(cfg)


def preview_menu(cfg: MultibootConfig) -> str:
    return render_menu_ipxe_text(cfg)


def preview_dhcp(cfg: MultibootConfig) -> str:
    text = render_dhcp_text(cfg)
    if text is None:
        return "# dhcp: omitted — Topology B / no simple-dhcpd block\n"
    return text


def preview_sftp(cfg: MultibootConfig) -> str:
    from multiboot.render.sftp import render_sftp_text

    text = render_sftp_text(cfg)
    if text is None:
        return "# sftp: omitted — no simple-sftpd staging block\n"
    return text


def preview_environment(cfg: MultibootConfig, key: str) -> str:
    idx = find_entry_index(cfg, key)
    entry = cfg.menu.entries[idx]
    if isinstance(entry, GapEntry):
        return f"# gap: {entry.label}\n"
    return entry_action_block(cfg, entry.model_dump())
