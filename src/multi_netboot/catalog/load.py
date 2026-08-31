"""Load and save vendor YAML catalogs."""

from __future__ import annotations

from pathlib import Path

import yaml

from multi_netboot.catalog import VendorCatalog
from multi_netboot.paths import catalogs_dir
from multi_netboot.yamlutil import atomic_yaml, require_id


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


def catalog_file(vendor: str, directory: Path | None = None) -> Path:
    return (directory or catalogs_dir()) / f"{require_id(vendor, what='vendor')}.yaml"


def save_catalog(cat: VendorCatalog, directory: Path | None = None) -> Path:
    require_id(cat.vendor, what="vendor")
    path = catalog_file(cat.vendor, directory)
    atomic_yaml(path, cat.model_dump(mode="json", exclude_none=True))
    return path


def delete_catalog(vendor: str, directory: Path | None = None) -> None:
    path = catalog_file(vendor, directory)
    if not path.is_file():
        raise FileNotFoundError(f"catalog not found: {vendor}")
    path.unlink()
