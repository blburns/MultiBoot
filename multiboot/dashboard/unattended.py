"""Edit unattended files under document_root/netboot/unattended/."""

from __future__ import annotations

from pathlib import Path

from multiboot.schema import MultibootConfig

_ALLOWED_SUFFIXES = {".cfg", ".ks", ".xml", ".yaml", ".yml", ""}
_ALLOWED_NAMES = {"user-data", "meta-data"}


def unattended_root(cfg: MultibootConfig) -> Path:
    base = Path(cfg.http.document_root) if cfg.http else Path("/srv/http")
    return (base / "netboot" / "unattended").resolve()


def _safe_path(cfg: MultibootConfig, rel: str) -> Path:
    root = unattended_root(cfg)
    cleaned = rel.lstrip("/").replace("\\", "/")
    if ".." in Path(cleaned).parts:
        raise ValueError("path traversal is not allowed")
    full = (root / cleaned).resolve()
    if full != root and root not in full.parents:
        raise ValueError("path must stay under unattended/")
    return full


def list_unattended(cfg: MultibootConfig) -> list[dict]:
    root = unattended_root(cfg)
    if not root.is_dir():
        return []
    items = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(root))
        items.append({"path": rel, "size": p.stat().st_size})
    return items


def read_unattended(cfg: MultibootConfig, rel: str) -> str:
    p = _safe_path(cfg, rel)
    if not p.is_file():
        raise FileNotFoundError(rel)
    return p.read_text(encoding="utf-8")


def write_unattended(cfg: MultibootConfig, rel: str, content: str) -> None:
    p = _safe_path(cfg, rel)
    name = p.name
    if p.suffix.lower() not in _ALLOWED_SUFFIXES and name not in _ALLOWED_NAMES:
        raise ValueError(f"refusing to write {name}")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
