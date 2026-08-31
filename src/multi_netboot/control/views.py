"""AdminLTE HTML views."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from multi_netboot import __version__
from multi_netboot.assets import expected_assets
from multi_netboot.audit import recent
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.control.fleet import daemon_snapshot
from multi_netboot.machines import load_machines
from multi_netboot.mirrors import load_mirror_catalog
from multi_netboot.profiles import load_profile_defs, load_profile_templates
from multi_netboot.site import list_sites, load_site

_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(_DIR / "templates"))


def _tojson(value, indent=None):
    import json

    from markupsafe import Markup

    return Markup(json.dumps(value, indent=indent).replace("<", "\\u003c"))


templates.env.filters["tojson"] = _tojson
templates.env.cache = None
router = APIRouter()

FAMILY_ICONS = {
    "debian-installer": "fab fa-debian",
    "subiquity": "fab fa-ubuntu",
    "anaconda": "fas fa-cube",
    "tools": "fas fa-toolbox",
}

FAMILY_LABELS = {
    "debian-installer": "Debian-style",
    "subiquity": "Ubuntu",
    "anaconda": "Rocky-style",
    "tools": "Tools",
}

NETBOOT_PRESETS = {
    "debian-installer": {
        "kind": "debian-installer",
        "kernel": "{mirror}/dists/{codename}/main/installer-{arch}/current/images/netboot/debian-installer/{arch}/linux",
        "initrd": "{mirror}/dists/{codename}/main/installer-{arch}/current/images/netboot/debian-installer/{arch}/initrd.gz",
        "staged_kernel": "assets/{vendor}/{version}/{arch}/linux",
        "staged_initrd": "assets/{vendor}/{version}/{arch}/initrd.gz",
        "cmdline": "",
        "variant_id": "netinst",
        "variant_label": "Netinstall",
        "profile_family": "debian-preseed",
    },
    "subiquity": {
        "kind": "live-server",
        "kernel": "{mirror}/ubuntu-{version}-live-server-{arch}/casper/vmlinuz",
        "initrd": "{mirror}/ubuntu-{version}-live-server-{arch}/casper/initrd",
        "staged_kernel": "assets/{vendor}/{version}/{arch}/vmlinuz",
        "staged_initrd": "assets/{vendor}/{version}/{arch}/initrd",
        "cmdline": "",
        "variant_id": "live-server",
        "variant_label": "Server (autoinstall)",
        "profile_family": "ubuntu-autoinstall",
    },
    "anaconda": {
        "kind": "anaconda",
        "kernel": "{mirror}/images/pxeboot/vmlinuz",
        "initrd": "{mirror}/images/pxeboot/initrd.img",
        "staged_kernel": "assets/{vendor}/{version}/{arch}/vmlinuz",
        "staged_initrd": "assets/{vendor}/{version}/{arch}/initrd.img",
        "cmdline": "",
        "variant_id": "anaconda",
        "variant_label": "Anaconda (kickstart)",
        "profile_family": "anaconda-ks",
    },
    "tools": {
        "kind": "linux-live",
        "kernel": "{mirror}/live/vmlinuz",
        "initrd": "{mirror}/live/initrd.img",
        "staged_kernel": "assets/{vendor}/{version}/{arch}/vmlinuz",
        "staged_initrd": "assets/{vendor}/{version}/{arch}/initrd.img",
        "cmdline": "",
        "variant_id": "live",
        "variant_label": "Live",
        "profile_family": None,
    },
}

HUB_TABS = ("network", "offers", "machines", "publish")


def _fmt_ts(ts: object) -> str:
    if not ts:
        return ""
    text = str(ts).replace("T", " ")
    if "." in text:
        text = text.split(".", 1)[0]
    if "+" in text:
        text = text.split("+", 1)[0]
    return text[:19]


def _ctx(page: str, **extra) -> dict:
    crumbs = extra.pop("crumbs", [{"label": "Home", "href": "/"}, {"label": page.title()}])
    return {
        "page": page,
        "crumbs": crumbs,
        "version": __version__,
        "family_icons": FAMILY_ICONS,
        "family_labels": FAMILY_LABELS,
        **extra,
    }


def _var_rows(values: dict) -> list[dict]:
    rows = []
    for key, raw in values.items():
        if isinstance(raw, list):
            value = ", ".join(str(x) for x in raw)
        elif isinstance(raw, dict):
            import json

            value = json.dumps(raw)
        else:
            value = "" if raw is None else str(raw)
        rows.append({"key": key, "value": value})
    return rows


def _pxe_offers(site, catalogs, defs) -> list[dict]:
    offers = []
    for cat in catalogs:
        for rel in cat.releases:
            for var in rel.variants:
                bound = [
                    b
                    for b in site.bindings
                    if b.vendor == cat.vendor and b.release == rel.id and b.variant == var.id
                ]
                instance = bound[0].instance if bound else f"{cat.vendor}-{site.id}"
                inst = site.profile_instances.get(instance)
                profile_id = inst.profile if inst else None
                if profile_id is None and var.profile_family:
                    for pid, pdef in defs.items():
                        if pdef.family == var.profile_family:
                            profile_id = pid
                            break
                merged: dict = {}
                if profile_id and profile_id in defs:
                    merged.update(defs[profile_id].defaults)
                if inst:
                    merged.update(inst.vars)
                offers.append(
                    {
                        "vendor": cat.vendor,
                        "vendor_label": cat.label,
                        "mirror_key": cat.mirror_key,
                        "release": rel.id,
                        "release_label": rel.label or rel.id,
                        "variant": var.id,
                        "variant_label": var.label,
                        "arches": list(rel.arches),
                        "profile_family": var.profile_family,
                        "enabled": bool(bound),
                        "mirror_id": site.mirror_map.get(cat.mirror_key) or "",
                        "instance": instance,
                        "profile": profile_id or "",
                        "var_rows": _var_rows(merged),
                    }
                )
    return offers


def _site_cards(sites) -> list[dict]:
    events = recent(80)
    cards = []
    for site in sites:
        last_pub = next(
            (
                _fmt_ts(e.get("ts"))
                for e in reversed(events)
                if e.get("site") == site.id and e.get("action") in ("apply", "site-apply")
            ),
            "",
        )
        machines = load_machines(site.id)
        cards.append(
            {
                "site": site,
                "machine_count": len(machines),
                "has_mirrors": bool(site.mirror_map),
                "has_offers": bool(site.bindings),
                "last_publish": last_pub,
            }
        )
    return cards


def _hub_context(site_id: str, tab: str) -> dict | None:
    try:
        cfg = load_site(site_id)
    except FileNotFoundError:
        return None
    catalogs = load_catalogs()
    defs = load_profile_defs()
    mirrors = load_mirror_catalog()
    machines = load_machines(site_id)
    assets = expected_assets(cfg)
    snap = daemon_snapshot(site_id)
    tab = tab if tab in HUB_TABS else "network"
    return {
        "site": cfg,
        "site_id": cfg.id,
        "tab": tab,
        "site_doc": cfg.model_dump(mode="json"),
        "mirror_ids": list(mirrors.mirrors),
        "mirrors": mirrors.mirrors,
        "catalogs": catalogs,
        "offers": _pxe_offers(cfg, catalogs, defs),
        "defs": defs,
        "machines": machines,
        "assets": assets,
        "ready": sum(1 for a in assets if a.ready),
        "daemons": snap.get("processes") or [],
    }


@router.get("/", response_class=HTMLResponse)
def overview(request: Request):
    sites = [load_site(s) for s in list_sites()]
    catalogs = load_catalogs()
    cards = _site_cards(sites)
    return templates.TemplateResponse(
        request,
        "overview.html",
        _ctx(
            "overview",
            header="Home",
            sites=sites,
            site_cards=cards,
            vendor_count=len(catalogs),
            profile_count=len(load_profile_defs()),
            machine_count=sum(c["machine_count"] for c in cards),
            audit=[
                {
                    "ts": _fmt_ts(e.get("ts")),
                    "who": e.get("who"),
                    "action": e.get("action"),
                    "site": e.get("site"),
                }
                for e in recent(8)
            ],
            crumbs=[{"label": "Home"}],
        ),
    )


@router.get("/catalog", response_class=HTMLResponse)
def catalog_page(request: Request):
    catalogs = load_catalogs()
    return templates.TemplateResponse(
        request,
        "catalog.html",
        _ctx(
            "catalog",
            header="Catalog",
            catalogs=catalogs,
            vendor_docs={c.vendor: c.model_dump(mode="json") for c in catalogs},
            mirrors=load_mirror_catalog().mirrors,
            netboot_presets=NETBOOT_PRESETS,
        ),
    )


@router.get("/templates", response_class=HTMLResponse)
def library_page(request: Request):
    defs = load_profile_defs()
    profile_docs = {
        pid: {
            "meta": p.model_dump(mode="json"),
            "templates": load_profile_templates(p),
        }
        for pid, p in defs.items()
    }
    return templates.TemplateResponse(
        request,
        "library.html",
        _ctx(
            "templates",
            header="Install templates",
            defs=defs,
            profile_docs=profile_docs,
        ),
    )


@router.get("/profiles")
def profiles_redirect(site: str | None = None):
    if site:
        return RedirectResponse(f"/sites/{site}?tab=offers", status_code=302)
    return RedirectResponse("/templates", status_code=302)


@router.get("/sites", response_class=HTMLResponse)
def sites_page(request: Request):
    sites = [load_site(s) for s in list_sites()]
    return templates.TemplateResponse(
        request,
        "sites.html",
        _ctx("sites", header="Sites", sites=_site_cards(sites)),
    )


@router.get("/sites/{site_id}", response_class=HTMLResponse)
def site_hub(request: Request, site_id: str, tab: str = "network"):
    data = _hub_context(site_id, tab)
    if data is None:
        return RedirectResponse("/sites", status_code=302)
    cfg = data["site"]
    return templates.TemplateResponse(
        request,
        "site_hub.html",
        _ctx(
            "sites",
            header=cfg.label,
            crumbs=[
                {"label": "Home", "href": "/"},
                {"label": "Sites", "href": "/sites"},
                {"label": cfg.id},
            ],
            **data,
        ),
    )


@router.get("/sites/{site_id}/edit")
def site_edit_redirect(site_id: str):
    return RedirectResponse(f"/sites/{site_id}?tab=network", status_code=302)


@router.get("/machines")
def machines_redirect(site: str = "lab"):
    return RedirectResponse(f"/sites/{site}?tab=machines", status_code=302)


@router.get("/apply")
def apply_redirect(site: str = "lab"):
    return RedirectResponse(f"/sites/{site}?tab=publish", status_code=302)


@router.get("/fleet")
def fleet_redirect():
    ids = list_sites()
    if "lab" in ids:
        return RedirectResponse("/sites/lab?tab=publish", status_code=302)
    if not ids:
        return RedirectResponse("/sites", status_code=302)
    return RedirectResponse(f"/sites/{ids[0]}?tab=publish", status_code=302)
