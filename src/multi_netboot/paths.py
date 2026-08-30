"""Locate repo data, sites, and bundles from any working directory."""

from __future__ import annotations

from pathlib import Path


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in [here.parent, *here.parents]:
        if (p / "src" / "multi_netboot").is_dir() and (p / "data" / "catalogs").is_dir():
            return p
        if (p / "ORIG").is_dir() and (p / "pyproject.toml").is_file() and (p / "src").is_dir():
            return p
    return Path.cwd()


def data_dir() -> Path:
    return repo_root() / "data"


def catalogs_dir() -> Path:
    return data_dir() / "catalogs"


def profiles_dir() -> Path:
    return data_dir() / "profiles"


def sites_dir() -> Path:
    return repo_root() / "sites"


def bundles_dir() -> Path:
    return repo_root() / "bundles"


def mirrors_path() -> Path:
    return data_dir() / "mirrors.yaml"
