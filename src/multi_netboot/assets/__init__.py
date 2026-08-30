"""Stage kernel/initrd paths and report asset readiness (offline checksums)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from multi_netboot.catalog import VendorCatalog
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.menu.compile import format_netboot
from multi_netboot.mirrors import resolve_for_release
from multi_netboot.site import SiteConfig


@dataclass
class AssetStatus:
    vendor: str
    release: str
    arch: str
    staged_kernel: str
    staged_initrd: str
    source_kernel: str
    source_initrd: str
    kernel_present: bool
    initrd_present: bool
    kernel_sha256: str | None = None
    initrd_sha256: str | None = None

    @property
    def ready(self) -> bool:
        return self.kernel_present and self.initrd_present


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_assets(
    site: SiteConfig,
    catalogs: list[VendorCatalog] | None = None,
) -> list[AssetStatus]:
    catalogs = catalogs if catalogs is not None else load_catalogs()
    rows: list[AssetStatus] = []
    for cat in catalogs:
        for rel in cat.releases:
            for arch in rel.arches:
                mirror = resolve_for_release(
                    site, cat, rel.version, arch, rel.codename
                )
                sk = format_netboot(
                    rel.netboot.staged_kernel, mirror=mirror, release=rel, arch=arch
                )
                si = format_netboot(
                    rel.netboot.staged_initrd, mirror=mirror, release=rel, arch=arch
                )
                src_k = format_netboot(
                    rel.netboot.kernel, mirror=mirror, release=rel, arch=arch
                )
                src_i = format_netboot(
                    rel.netboot.initrd, mirror=mirror, release=rel, arch=arch
                )
                rows.append(
                    AssetStatus(
                        vendor=cat.vendor,
                        release=rel.id,
                        arch=arch,
                        staged_kernel=sk,
                        staged_initrd=si,
                        source_kernel=src_k,
                        source_initrd=src_i,
                        kernel_present=False,
                        initrd_present=False,
                    )
                )
    return rows


def scan_http_tree(site: SiteConfig, http_netboot_root: Path) -> list[AssetStatus]:
    rows = expected_assets(site)
    for row in rows:
        k = http_netboot_root / row.staged_kernel
        i = http_netboot_root / row.staged_initrd
        row.kernel_present = k.is_file()
        row.initrd_present = i.is_file()
        if row.kernel_present:
            row.kernel_sha256 = _sha256(k)
        if row.initrd_present:
            row.initrd_sha256 = _sha256(i)
    return rows
