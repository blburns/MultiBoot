"""Load vendor YAML catalogs."""

from __future__ import annotations

from pathlib import Path

import yaml

from multi_netboot.catalog import VendorCatalog
from multi_netboot.paths import catalogs_dir


def load_catalogs(directory: Path | None = None) -> list[VendorCatalog]:
    d = directory or catalogs_dir()
    catalogs: list[VendorCatalog] = []
    for path in sorted(d.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        catalogs.append(VendorCatalog.model_validate(raw))
    catalogs.sort(key=lambda c: (c.menu_order, c.vendor))
    vendors = [c.vendor for c in catalogs]
    if len(vendors) != len(set(vendors)):
        raise ValueError(f"duplicate catalog vendor ids: {vendors}")
    return catalogs


def catalog_by_vendor(catalogs: list[VendorCatalog], vendor: str) -> VendorCatalog:
    for c in catalogs:
        if c.vendor == vendor:
            return c
    raise KeyError(vendor)
