"""Preset boot environment templates for the dashboard wizard."""

from __future__ import annotations

from typing import Any

from multiboot.schema import MultibootConfig


def _base(cfg: MultibootConfig) -> str:
    return cfg.network.http_base_url.rstrip("/")


def catalog(cfg: MultibootConfig) -> list[dict[str, Any]]:
    root = _base(cfg)
    return [
        {
            "id": "debian_preseed",
            "label": "Debian netinst (preseed)",
            "group": "linux",
            "entry": {
                "type": "linux",
                "id": "debian12",
                "label": "Debian 12 netinst (preseed)",
                "kernel": "assets/debian/vmlinuz",
                "initrd": "assets/debian/initrd.gz",
                "cmdline": (
                    f"auto=true priority=critical vga=788 "
                    f"preseed/url={root}/unattended/preseed/debian.cfg"
                ),
                "enabled": True,
            },
        },
        {
            "id": "ubuntu_autoinstall",
            "label": "Ubuntu Server autoinstall",
            "group": "linux",
            "entry": {
                "type": "linux",
                "id": "ubuntu2404",
                "label": "Ubuntu 24.04 Server (autoinstall)",
                "kernel": "assets/ubuntu/vmlinuz",
                "initrd": "assets/ubuntu/initrd",
                "cmdline": f"autoinstall ds=nocloud-net;s={root}/unattended/autoinstall/",
                "enabled": True,
            },
        },
        {
            "id": "rocky_kickstart",
            "label": "Rocky Linux kickstart",
            "group": "linux",
            "entry": {
                "type": "linux",
                "id": "rocky9",
                "label": "Rocky Linux 9 (kickstart)",
                "kernel": "assets/rocky/vmlinuz",
                "initrd": "assets/rocky/initrd.img",
                "cmdline": (
                    f"inst.ks={root}/unattended/kickstart/rocky.ks "
                    f"inst.repo={root}/assets/rocky/os"
                ),
                "enabled": True,
            },
        },
        {
            "id": "clonezilla",
            "label": "Clonezilla live",
            "group": "rescue",
            "entry": {
                "type": "linux",
                "id": "clonezilla",
                "label": "Clonezilla live",
                "kernel": "assets/clonezilla/vmlinuz",
                "initrd": "assets/clonezilla/initrd.img",
                "cmdline": "boot=live union=overlay username=user",
                "enabled": True,
            },
        },
        {
            "id": "winpe_wimboot",
            "label": "Windows PE (wimboot)",
            "group": "windows",
            "entry": {
                "type": "wimboot",
                "id": "winpe",
                "label": "Windows PE (custom)",
                "wimboot": "assets/winpe/wimboot",
                "bcd": "assets/winpe/BCD",
                "bootsdi": "assets/winpe/boot.sdi",
                "bootwim": "assets/winpe/boot.wim",
                "enabled": True,
            },
        },
        {
            "id": "memdisk_iso",
            "label": "Memdisk ISO (BIOS)",
            "group": "tools",
            "entry": {
                "type": "memdisk_iso",
                "id": "memdisk_iso",
                "label": "Memdisk ISO (BIOS, small image)",
                "memdisk": "isos/memdisk",
                "iso": "isos/tools/example.iso",
                "enabled": True,
            },
        },
        {
            "id": "chain_external",
            "label": "Chain to netboot.xyz",
            "group": "external",
            "entry": {
                "type": "chain",
                "id": "netbootxyz",
                "label": "netboot.xyz (external menu)",
                "url": "https://boot.netboot.xyz",
                "enabled": True,
            },
        },
        {
            "id": "gap",
            "label": "Menu gap",
            "group": "actions",
            "entry": {"type": "gap", "label": "--- Section ---"},
        },
        {
            "id": "local",
            "label": "Boot local disk",
            "group": "actions",
            "entry": {
                "type": "local",
                "id": "local",
                "label": "Boot local disk",
                "enabled": True,
            },
        },
        {
            "id": "shell",
            "label": "iPXE shell",
            "group": "actions",
            "entry": {
                "type": "shell",
                "id": "shell",
                "label": "iPXE shell",
                "enabled": True,
            },
        },
        {
            "id": "reboot",
            "label": "Reboot",
            "group": "actions",
            "entry": {
                "type": "reboot",
                "id": "reboot",
                "label": "Reboot",
                "enabled": True,
            },
        },
    ]


def template_by_id(cfg: MultibootConfig, template_id: str) -> dict[str, Any] | None:
    for item in catalog(cfg):
        if item["id"] == template_id:
            return item
    return None
