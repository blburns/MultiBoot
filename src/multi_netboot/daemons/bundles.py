"""Pin and fetch SimpleDaemons binaries + iPXE NBPs (not stored in git)."""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import urllib.request
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from multi_netboot.paths import bundles_dir, repo_root


class IpxeFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url: str
    sha256: str = ""


class IpxeSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dest_dir: str = "data/ipxe"
    files: list[IpxeFile] = Field(default_factory=list)


class DaemonSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    binary: str
    version: str = "pin-me"
    optional: bool = False


class BundleManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = 1
    platforms: list[str]
    ipxe: IpxeSpec = Field(default_factory=IpxeSpec)
    daemons: list[DaemonSpec] = Field(default_factory=list)


def current_platform() -> str:
    sysname = platform.system().lower()
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        arch = "amd64"
    elif machine in ("aarch64", "arm64"):
        arch = "arm64"
    else:
        arch = machine
    if sysname == "darwin":
        return f"darwin-{arch}"
    if sysname == "linux":
        return f"linux-{arch}"
    return f"{sysname}-{arch}"


def load_manifest(path: Path | None = None) -> BundleManifest:
    p = path or (bundles_dir() / "manifest.yaml")
    return BundleManifest.model_validate(yaml.safe_load(p.read_text(encoding="utf-8")))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out)


def fetch_ipxe(manifest: BundleManifest, *, dry_run: bool = False) -> list[str]:
    dest = repo_root() / manifest.ipxe.dest_dir
    log: list[str] = []
    for item in manifest.ipxe.files:
        target = dest / item.name
        if dry_run:
            log.append(f"would fetch {item.name} from {item.url} -> {target}")
            continue
        _download(item.url, target)
        if item.sha256:
            got = _sha256_file(target)
            if got != item.sha256:
                raise ValueError(f"{item.name} sha256 mismatch: {got} != {item.sha256}")
        log.append(f"fetched {item.name}")
    return log


def fetch_daemons(
    manifest: BundleManifest,
    platform_id: str | None = None,
    *,
    dry_run: bool = False,
) -> list[str]:
    plat = platform_id or current_platform()
    if plat not in manifest.platforms:
        raise ValueError(f"unsupported platform {plat}; known {manifest.platforms}")
    dest_dir = bundles_dir() / plat
    dest_dir.mkdir(parents=True, exist_ok=True)
    root = os.environ.get("MULTI_NETBOOT_BUNDLE_ROOT")
    log: list[str] = []
    for d in manifest.daemons:
        dest = dest_dir / d.binary
        src: Path | None = None
        if root:
            candidate = Path(root) / plat / d.binary
            if candidate.is_file():
                src = candidate
        if src is None:
            found = shutil.which(d.binary)
            if found:
                src = Path(found)
        if src is None:
            msg = f"missing {d.binary} for {plat} (set MULTI_NETBOOT_BUNDLE_ROOT or PATH)"
            if d.optional:
                log.append(f"skip optional {d.binary}: {msg}")
                continue
            if dry_run:
                log.append(f"would fail: {msg}")
                continue
            raise FileNotFoundError(msg)
        if dry_run:
            log.append(f"would copy {src} -> {dest}")
            continue
        shutil.copy2(src, dest)
        dest.chmod(dest.stat().st_mode | 0o111)
        log.append(f"copied {d.binary} from {src}")
    return log


def binary_path(name: str, platform_id: str | None = None) -> Path | None:
    plat = platform_id or current_platform()
    p = bundles_dir() / plat / name
    if p.is_file():
        return p
    found = shutil.which(name)
    return Path(found) if found else None
