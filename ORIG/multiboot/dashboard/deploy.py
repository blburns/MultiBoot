"""Copy rendered dist/ artifacts to daemon paths (opt-in)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from multiboot.schema import DeployConfig, MultibootConfig
from multiboot.store import ConfigStore


def deploy_enabled() -> bool:
    return os.environ.get("MULTIBOOT_ALLOW_DEPLOY") == "1"


def load_sidecar(store: ConfigStore) -> DeployConfig | None:
    side = store.config_path.with_name("multiboot.deploy.yaml")
    if not side.is_file():
        return None
    import yaml

    raw = yaml.safe_load(side.read_text(encoding="utf-8")) or {}
    paths = raw.get("paths", raw)
    return DeployConfig.model_validate(paths)


def resolve_deploy(cfg: MultibootConfig, store: ConfigStore) -> DeployConfig | None:
    return cfg.deploy or load_sidecar(store)


def plan_copy(cfg: MultibootConfig, store: ConfigStore) -> list[dict[str, Any]]:
    dest = resolve_deploy(cfg, store)
    dist = store.dist_path
    if dest is None:
        return []
    ops: list[dict[str, Any]] = []

    def add(src: Path, target: str | None, kind: str) -> None:
        if not target:
            return
        ops.append(
            {
                "kind": kind,
                "src": str(src),
                "dest": target,
                "src_exists": src.exists(),
            }
        )

    add(dist / "dhcp" / "multiboot-dhcp.yaml", dest.dhcp, "file")
    add(dist / "tftp" / "multiboot-tftpd.json", dest.tftp_json, "file")
    add(dist / "http" / "multiboot-httpd.yaml", dest.httpd, "file")
    add(dist / "http" / "netboot", dest.http_netboot, "tree")
    add(dist / "tftp-root", dest.tftp_root, "tree")
    add(dist / "sftp" / "multiboot-sftpd.yaml", dest.sftp, "file")
    return ops


def apply_copy(ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results = []
    for op in ops:
        src = Path(op["src"])
        dest = Path(op["dest"])
        if not src.exists():
            results.append({**op, "ok": False, "detail": "source missing — render first"})
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if op["kind"] == "tree":
            if dest.exists():
                shutil.copytree(src, dest, dirs_exist_ok=True)
            else:
                shutil.copytree(src, dest)
        else:
            shutil.copy2(src, dest)
        results.append({**op, "ok": True, "detail": "copied"})
    return results
