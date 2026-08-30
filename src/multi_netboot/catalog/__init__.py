"""Vendor catalog schema."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class NetbootFiles(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["debian-installer", "live-server", "anaconda", "linux-live"] = "debian-installer"
    kernel: str
    initrd: str
    staged_kernel: str
    staged_initrd: str
    cmdline: str = ""


class Variant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    profile_family: str | None = None
    cmdline: str | None = None


class Release(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    version: str
    label: str | None = None
    codename: str | None = None
    arches: list[str]
    variants: list[Variant]
    netboot: NetbootFiles


class VendorCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor: str
    label: str
    family: Literal["debian-installer", "subiquity", "anaconda", "tools"]
    mirror_key: str
    menu_order: int = 100
    releases: list[Release]
