"""AdminLTE HTML views."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from multi_netboot.assets import expected_assets
from multi_netboot.audit import recent
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.control.fleet import probe_site
from multi_netboot.mirrors import load_mirror_catalog
from multi_netboot.profiles import load_profile_defs
from multi_netboot.site import list_sites, load_site

_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(_DIR / "templates"))


def _tojson(value, indent=None):
    import json

    return json.dumps(value, indent=indent)


templates.env.filters["tojson"] = _tojson
# Python 3.14: Jinja2's LRU cache key is unhashable when globals include dicts.
templates.env.cache = None
router = APIRouter()


def _ctx(page: str, **extra) -> dict:
    crumbs = extra.pop("crumbs", [{"label": "Home", "href": "/"}, {"label": page.title()}])
    return {"page": page, "crumbs": crumbs, **extra}


@router.get("/", response_class=HTMLResponse)
def overview(request: Request):
    sites = [load_site(s) for s in list_sites()]
    catalogs = load_catalogs()
    return templates.TemplateResponse(
        request,
        "overview.html",
        _ctx(
            "overview",
            header="Overview",
            sites=sites,
            vendor_count=len(catalogs),
            profile_count=len(load_profile_defs()),
            audit=recent(8),
            crumbs=[{"label": "Overview"}],
        ),
    )


@router.get("/catalog", response_class=HTMLResponse)
def catalog_page(request: Request):
    return templates.TemplateResponse(
        request,
        "catalog.html",
        _ctx(
            "catalog",
            header="Catalog",
            catalogs=load_catalogs(),
            mirrors=load_mirror_catalog().mirrors,
        ),
    )


@router.get("/profiles", response_class=HTMLResponse)
def profiles_page(request: Request, site: str = "lab"):
    try:
        cfg = load_site(site)
    except FileNotFoundError:
        cfg = None
    return templates.TemplateResponse(
        request,
        "profiles.html",
        _ctx(
            "profiles",
            header="Profiles",
            defs=load_profile_defs(),
            site=cfg,
            site_id=site,
            site_ids=list_sites(),
        ),
    )


@router.get("/sites", response_class=HTMLResponse)
def sites_page(request: Request):
    sites = [load_site(s) for s in list_sites()]
    return templates.TemplateResponse(
        request,
        "sites.html",
        _ctx("sites", header="Sites", sites=sites),
    )


@router.get("/apply", response_class=HTMLResponse)
def apply_page(request: Request, site: str = "lab"):
    try:
        cfg = load_site(site)
        assets = expected_assets(cfg)
    except FileNotFoundError:
        cfg = None
        assets = []
    return templates.TemplateResponse(
        request,
        "apply.html",
        _ctx(
            "apply",
            header="Apply",
            site=cfg,
            site_id=site,
            site_ids=list_sites(),
            assets=assets,
            ready=sum(1 for a in assets if a.ready),
        ),
    )


@router.get("/fleet", response_class=HTMLResponse)
def fleet_page(request: Request):
    fleet = [probe_site(s) for s in list_sites()]
    return templates.TemplateResponse(
        request,
        "fleet.html",
        _ctx("fleet", header="Fleet", fleet=fleet),
    )
