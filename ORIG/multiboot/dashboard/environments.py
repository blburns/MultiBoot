"""Menu entry helpers for the dashboard API."""

from __future__ import annotations

import re
from typing import Any

from pydantic import TypeAdapter

from multiboot.schema import GapEntry, MenuEntry, MultibootConfig

_GAP_KEY = re.compile(r"^gap-(\d+)$")
_menu_entry_adapter = TypeAdapter(MenuEntry)


def entry_key(index: int, entry: MenuEntry) -> str:
    if isinstance(entry, GapEntry):
        return f"gap-{index}"
    return entry.id


def find_entry_index(cfg: MultibootConfig, key: str) -> int:
    for i, entry in enumerate(cfg.menu.entries):
        if entry_key(i, entry) == key:
            return i
    if _GAP_KEY.match(key):
        idx = int(key.split("-", 1)[1])
        if 0 <= idx < len(cfg.menu.entries) and isinstance(cfg.menu.entries[idx], GapEntry):
            return idx
    for i, entry in enumerate(cfg.menu.entries):
        if not isinstance(entry, GapEntry) and entry.id == key:
            return i
    raise KeyError(key)


def entry_to_api(index: int, entry: MenuEntry) -> dict[str, Any]:
    data = entry.model_dump()
    data["index"] = index
    data["key"] = entry_key(index, entry)
    return data


def list_entries(cfg: MultibootConfig) -> list[dict[str, Any]]:
    return [entry_to_api(i, e) for i, e in enumerate(cfg.menu.entries)]


def parse_entry(payload: dict[str, Any]) -> MenuEntry:
    body = {k: v for k, v in payload.items() if k not in ("index", "key")}
    return _menu_entry_adapter.validate_python(body)


def append_entry(cfg: MultibootConfig, payload: dict[str, Any]) -> MultibootConfig:
    entry = parse_entry(payload)
    if not isinstance(entry, GapEntry):
        for e in cfg.menu.entries:
            if not isinstance(e, GapEntry) and e.id == entry.id:
                raise ValueError(f"duplicate menu id: {entry.id}")
    entries = list(cfg.menu.entries) + [entry]
    return cfg.model_copy(update={"menu": cfg.menu.model_copy(update={"entries": entries})})


def replace_entry(cfg: MultibootConfig, key: str, payload: dict[str, Any]) -> MultibootConfig:
    idx = find_entry_index(cfg, key)
    entry = parse_entry(payload)
    if not isinstance(entry, GapEntry):
        for i, e in enumerate(cfg.menu.entries):
            if i != idx and not isinstance(e, GapEntry) and e.id == entry.id:
                raise ValueError(f"duplicate menu id: {entry.id}")
    entries = list(cfg.menu.entries)
    entries[idx] = entry
    return cfg.model_copy(update={"menu": cfg.menu.model_copy(update={"entries": entries})})


def delete_entry(cfg: MultibootConfig, key: str) -> MultibootConfig:
    idx = find_entry_index(cfg, key)
    entry = cfg.menu.entries[idx]
    if not isinstance(entry, GapEntry) and entry.id == cfg.menu.default:
        raise ValueError(f"cannot delete menu.default entry: {entry.id}")
    entries = [e for i, e in enumerate(cfg.menu.entries) if i != idx]
    return cfg.model_copy(update={"menu": cfg.menu.model_copy(update={"entries": entries})})


def unique_id(cfg: MultibootConfig, base: str) -> str:
    existing = {
        e.id for e in cfg.menu.entries if not isinstance(e, GapEntry)
    }
    if base not in existing:
        return base
    n = 2
    while f"{base}-{n}" in existing:
        n += 1
    return f"{base}-{n}"


def clone_entry(cfg: MultibootConfig, key: str) -> MultibootConfig:
    idx = find_entry_index(cfg, key)
    src = cfg.menu.entries[idx]
    data = src.model_dump()
    if isinstance(src, GapEntry):
        data["label"] = src.label
    else:
        data["id"] = unique_id(cfg, f"{src.id}-copy")
        data["label"] = f"{src.label} (copy)"
    return append_entry(cfg, data)


def patch_entry(cfg: MultibootConfig, key: str, patch: dict[str, Any]) -> MultibootConfig:
    idx = find_entry_index(cfg, key)
    data = cfg.menu.entries[idx].model_dump()
    data.update({k: v for k, v in patch.items() if k not in ("index", "key")})
    return replace_entry(cfg, key, data)


def delete_entries(cfg: MultibootConfig, keys: list[str]) -> MultibootConfig:
    for key in keys:
        cfg = delete_entry(cfg, key)
    return cfg


def reorder_entries(cfg: MultibootConfig, keys: list[str]) -> MultibootConfig:
    if len(keys) != len(cfg.menu.entries):
        raise ValueError("order list length must match entry count")
    by_key = {entry_key(i, e): e for i, e in enumerate(cfg.menu.entries)}
    missing = [k for k in keys if k not in by_key]
    if missing:
        raise ValueError(f"unknown entry keys: {missing}")
    entries = [by_key[k] for k in keys]
    return cfg.model_copy(update={"menu": cfg.menu.model_copy(update={"entries": entries})})
