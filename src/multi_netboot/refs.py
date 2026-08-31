"""Who uses a catalog vendor, profile, or mirror (block deletes while referenced)."""

from __future__ import annotations

from multi_netboot.machines import load_machines
from multi_netboot.site import list_sites, load_site


def vendor_refs(vendor: str) -> list[str]:
    hits: list[str] = []
    for sid in list_sites():
        site = load_site(sid)
        if any(b.vendor == vendor for b in site.bindings):
            hits.append(f"site {sid} binding")
        for machine in load_machines(sid):
            if machine.assignment and machine.assignment.vendor == vendor:
                hits.append(f"site {sid} machine {machine.id}")
    return hits


def profile_refs(profile_id: str) -> list[str]:
    hits: list[str] = []
    for sid in list_sites():
        site = load_site(sid)
        for name, inst in site.profile_instances.items():
            if inst.profile == profile_id:
                hits.append(f"site {sid} instance {name}")
    return hits


def mirror_refs(mirror_id: str) -> list[str]:
    hits: list[str] = []
    for sid in list_sites():
        site = load_site(sid)
        for key, value in site.mirror_map.items():
            if value == mirror_id:
                hits.append(f"site {sid} mirror_map.{key}")
    return hits
