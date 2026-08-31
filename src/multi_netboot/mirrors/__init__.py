"""Named mirrors and per-site binding."""

from __future__ import annotations

from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field

from multi_netboot.catalog import VendorCatalog
from multi_netboot.paths import mirrors_path
from multi_netboot.site import SiteConfig

RPM_ARCH = {"amd64": "x86_64", "arm64": "aarch64", "x86_64": "x86_64", "aarch64": "aarch64"}


class MirrorDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    type: str = Field(default="http", description="http or http_tree (air-gap local tree)")
    note: str | None = None


class MirrorCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mirrors: dict[str, MirrorDef]


class ResolvedMirror(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    type: str
    url: str
    scheme: str
    host: str
    path: str
    note: str | None = None


def load_mirror_catalog(path=None) -> MirrorCatalog:
    p = path or mirrors_path()
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    return MirrorCatalog.model_validate(raw)


def save_mirror_catalog(catalog: MirrorCatalog, path=None) -> None:
    from multi_netboot.yamlutil import atomic_yaml

    p = path or mirrors_path()
    atomic_yaml(p, catalog.model_dump(mode="json", exclude_none=True))


def put_mirror(mirror_id: str, definition: MirrorDef, path=None) -> MirrorCatalog:
    from multi_netboot.yamlutil import require_id

    require_id(mirror_id, what="mirror")
    cat = load_mirror_catalog(path)
    cat.mirrors[mirror_id] = definition
    save_mirror_catalog(cat, path)
    return cat


def delete_mirror(mirror_id: str, path=None) -> MirrorCatalog:
    cat = load_mirror_catalog(path)
    if mirror_id not in cat.mirrors:
        raise KeyError(f"unknown mirror id: {mirror_id}")
    del cat.mirrors[mirror_id]
    save_mirror_catalog(cat, path)
    return cat


def rpm_arch(arch: str) -> str:
    return RPM_ARCH.get(arch, arch)


def expand_url(url: str, *, version: str = "", arch: str = "", codename: str = "") -> str:
    return url.format(
        version=version,
        arch=arch,
        rpm_arch=rpm_arch(arch) if arch else "",
        codename=codename,
    ).rstrip("/")


def parse_mirror_url(url: str) -> tuple[str, str, str]:
    parsed = urlparse(url)
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    if not parsed.netloc:
        raise ValueError(f"mirror URL missing host: {url}")
    return parsed.scheme or "http", parsed.netloc, path or "/"


def resolve_mirror(
    catalog: MirrorCatalog,
    mirror_id: str,
    *,
    version: str = "",
    arch: str = "",
    codename: str = "",
) -> ResolvedMirror:
    if mirror_id not in catalog.mirrors:
        raise KeyError(f"unknown mirror id: {mirror_id}")
    m = catalog.mirrors[mirror_id]
    url = expand_url(m.url, version=version, arch=arch, codename=codename)
    scheme, host, path = parse_mirror_url(url)
    return ResolvedMirror(
        id=mirror_id,
        type=m.type,
        url=url,
        scheme=scheme,
        host=host,
        path=path,
        note=m.note,
    )


def site_mirror_id(site: SiteConfig, vendor: VendorCatalog) -> str:
    if vendor.mirror_key in site.mirror_map:
        return site.mirror_map[vendor.mirror_key]
    raise KeyError(
        f"site '{site.id}' has no mirror_map entry for catalog key '{vendor.mirror_key}'"
    )


def resolve_for_release(
    site: SiteConfig,
    vendor: VendorCatalog,
    version: str,
    arch: str,
    codename: str | None,
    catalog: MirrorCatalog | None = None,
) -> ResolvedMirror:
    cat = catalog or load_mirror_catalog()
    mid = site_mirror_id(site, vendor)
    return resolve_mirror(
        cat,
        mid,
        version=version,
        arch=arch,
        codename=codename or "",
    )
