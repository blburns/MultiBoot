"""Emit simple-tftpd JSON."""

from __future__ import annotations

import json
from pathlib import Path

from multiboot.schema import MultibootConfig


def render_tftpd_json(cfg: MultibootConfig, dest: Path) -> None:
    if not cfg.tftp:
        return
    t = cfg.tftp
    doc = {
        "network": {
            "listen_address": t.listen_address,
            "listen_port": t.listen_port,
            "ipv6_enabled": t.ipv6_enabled,
        },
        "filesystem": {
            "root_directory": t.root_directory,
            "allowed_directories": [t.root_directory],
        },
        "security": {
            "read_enabled": True,
            "write_enabled": False,
            "max_file_size": t.max_file_size,
            "overwrite_protection": True,
            "allowed_extensions": t.allowed_extensions,
            "allowed_clients": [],
        },
        "performance": {
            "block_size": 1432,
            "timeout": 5,
            "window_size": 4,
            "max_retries": 5,
        },
        "logging": {
            "level": "INFO",
            "log_file": "/var/log/simple-tftpd.log",
            "console_logging": True,
        },
    }
    dest.write_text(json.dumps(doc, indent=4) + "\n", encoding="utf-8")
