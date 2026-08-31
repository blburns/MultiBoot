"""Stage kernel/initrd paths and report asset readiness (offline checksums)."""

from __future__ import annotations

import hashlib
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from multi_netboot.catalog import VendorCatalog
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.machines import Machine, load_machines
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


@dataclass
class FetchPlan:
    vendor: str
    release: str
    arch: str
    kind: str
    url: str
    dest: str
    status: str
    note: str = ""


def _bound_keys(site: SiteConfig, machines: list[Machine] | None) -> set[tuple[str, str, str]]:
    keys = {(b.vendor, b.release, b.arch) for b in site.bindings}
    for m in machines or []:
        if m.assignment:
            keys.add((m.assignment.vendor, m.assignment.release, m.assignment.arch))
    return keys


def fetch_assets(
    site: SiteConfig,
    dest_root: Path,
    *,
    dry_run: bool = True,
    bound_only: bool = True,
    machines: list[Machine] | None = None,
) -> list[FetchPlan]:
    """Copy kernel/initrd from catalog URLs into the HTTP netboot tree.

    Tests and default CLI use dry_run. Live fetch is operator-initiated.
    """
    if machines is None:
        machines = load_machines(site.id)
    bound = _bound_keys(site, machines)
    plans: list[FetchPlan] = []
    for row in expected_assets(site):
        if bound_only and (row.vendor, row.release, row.arch) not in bound:
            continue
        for kind, url, rel in (
            ("kernel", row.source_kernel, row.staged_kernel),
            ("initrd", row.source_initrd, row.staged_initrd),
        ):
            target = dest_root / rel
            plan = FetchPlan(
                vendor=row.vendor,
                release=row.release,
                arch=row.arch,
                kind=kind,
                url=url,
                dest=str(target),
                status="would-fetch",
            )
            if target.is_file():
                plan.status = "present"
                plan.note = "already staged"
                plans.append(plan)
                continue
            if dry_run:
                plan.status = "would-fetch"
                plans.append(plan)
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                with urllib.request.urlopen(url, timeout=120) as resp, target.open("wb") as out:
                    shutil.copyfileobj(resp, out)
                plan.status = "fetched"
            except OSError as exc:
                plan.status = "error"
                plan.note = str(exc)
            plans.append(plan)
    return plans
