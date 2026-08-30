"""Scan referenced netboot asset paths on disk."""

from __future__ import annotations

import hashlib
from pathlib import Path

from multiboot.schema import (
    ChainEntry,
    EchoEntry,
    GapEntry,
    LinuxEntry,
    LocalEntry,
    MemdiskIsoEntry,
    MultibootConfig,
    RebootEntry,
    ShellEntry,
    WimbootEntry,
)


def collect_asset_paths(cfg: MultibootConfig) -> list[str]:
    paths: list[str] = []
    for entry in cfg.menu.entries:
        if isinstance(entry, LinuxEntry):
            paths.extend([entry.kernel, entry.initrd])
        elif isinstance(entry, MemdiskIsoEntry):
            paths.extend([entry.memdisk, entry.iso])
        elif isinstance(entry, WimbootEntry):
            paths.extend(
                [
                    entry.wimboot,
                    entry.bcd,
                    entry.bootsdi,
                    entry.bootwim,
                ]
            )
            if entry.bootmgr:
                paths.append(entry.bootmgr)
            if entry.bootmgr_efi:
                paths.append(entry.bootmgr_efi)
        elif isinstance(
            entry,
            (GapEntry, LocalEntry, ShellEntry, RebootEntry, ChainEntry, EchoEntry),
        ):
            continue
    seen: set[str] = set()
    ordered: list[str] = []
    for p in paths:
        norm = p.lstrip("/")
        if norm not in seen:
            seen.add(norm)
            ordered.append(norm)
    return ordered


def netboot_root(cfg: MultibootConfig) -> Path:
    if cfg.http is not None:
        return Path(cfg.http.document_root) / "netboot"
    return Path("netboot")


def scan_assets(cfg: MultibootConfig) -> list[dict]:
    root = netboot_root(cfg)
    result: list[dict] = []
    for rel in collect_asset_paths(cfg):
        full = root / rel
        item: dict = {"path": rel, "exists": full.is_file()}
        if full.is_file():
            item["size"] = full.stat().st_size
        else:
            item["size"] = None
        result.append(item)
    return result


def missing_asset_count(cfg: MultibootConfig) -> int:
    return sum(1 for a in scan_assets(cfg) if not a["exists"])


def walk_tree(cfg: MultibootConfig, max_depth: int = 6) -> list[dict]:
    root = netboot_root(cfg).resolve()
    referenced = set(collect_asset_paths(cfg))
    if not root.is_dir():
        return []
    items: list[dict] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        try:
            rel = p.relative_to(root)
        except ValueError:
            continue
        if len(rel.parts) > max_depth:
            continue
        rel_s = str(rel)
        items.append(
            {
                "path": rel_s,
                "size": p.stat().st_size,
                "referenced": rel_s in referenced,
            }
        )
    return items


def checksum_file(cfg: MultibootConfig, rel: str) -> dict:
    root = netboot_root(cfg).resolve()
    cleaned = rel.lstrip("/").replace("\\", "/")
    if ".." in Path(cleaned).parts:
        raise ValueError("path traversal is not allowed")
    full = (root / cleaned).resolve()
    if full != root and root not in full.parents:
        raise ValueError("path must stay under netboot root")
    if not full.is_file():
        raise FileNotFoundError(rel)
    h = hashlib.sha256()
    with full.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return {"path": cleaned, "sha256": h.hexdigest(), "size": full.stat().st_size}
