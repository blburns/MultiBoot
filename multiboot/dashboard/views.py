"""AdminLTE HTML views."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from multiboot.dashboard.assets import missing_asset_count, scan_assets, walk_tree
from multiboot.dashboard.catalog import catalog, template_by_id
from multiboot.dashboard.deploy import deploy_enabled, plan_copy
from multiboot.dashboard.environments import find_entry_index, list_entries
from multiboot.dashboard.fleet import list_hosts
from multiboot.dashboard.status import run_checks
from multiboot.dashboard.unattended import list_unattended
from multiboot.store import ConfigStore

router = APIRouter()
_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def get_store(request: Request) -> ConfigStore:
    return request.app.state.store


def _ctx(request: Request, page: str, **extra):
    crumbs = extra.pop("crumbs", None) or [{"label": "Home", "href": "/"}]
    return {"request": request, "page": page, "crumbs": crumbs, **extra}


@router.get("/", response_class=HTMLResponse)
def overview(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    ts = store.last_render_time()
    rendered = (
        datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        if ts
        else "Never"
    )
    status = run_checks(store, cfg)
    entries = list_entries(cfg)
    assets = scan_assets(cfg)
    missing_set = {a["path"] for a in assets if not a["exists"]}
    return _TEMPLATES.TemplateResponse(
        request,
        "overview.html",
        _ctx(
            request,
            "overview",
            crumbs=[{"label": "Overview"}],
            cfg=cfg,
            entry_count=len(cfg.menu.entries),
            missing_assets=missing_asset_count(cfg),
            last_render=rendered,
            config_path=str(store.config_path),
            dist_path=str(store.dist_path),
            status=status,
            entries=entries,
            missing_set=missing_set,
            history=store.list_history()[:8],
            hosts=list_hosts(cfg),
        ),
    )


@router.get("/environments", response_class=HTMLResponse)
def environments_list(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    return _TEMPLATES.TemplateResponse(
        request,
        "environments.html",
        _ctx(
            request,
            "environments",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Environments"}],
            entries=list_entries(cfg),
            default=cfg.menu.default,
            templates=catalog(cfg),
        ),
    )


@router.get("/environments/new", response_class=HTMLResponse)
def environments_new(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    tmpl_id = request.query_params.get("template")
    entry = None
    if tmpl_id:
        item = template_by_id(cfg, tmpl_id)
        if item:
            entry = item["entry"]
    return _TEMPLATES.TemplateResponse(
        request,
        "environment_form.html",
        _ctx(
            request,
            "environments",
            crumbs=[
                {"label": "Overview", "href": "/"},
                {"label": "Environments", "href": "/environments"},
                {"label": "New"},
            ],
            entry=entry,
            key=None,
            entry_json=json.dumps(entry) if entry else "null",
            key_json="null",
            templates=catalog(cfg),
        ),
    )


@router.get("/environments/{key}", response_class=HTMLResponse)
def environments_edit(
    request: Request, key: str, store: ConfigStore = Depends(get_store)
) -> HTMLResponse:
    cfg = store.load()
    try:
        idx = find_entry_index(cfg, key)
    except KeyError:
        return HTMLResponse("Not found", status_code=404)
    entry = list_entries(cfg)[idx]
    return _TEMPLATES.TemplateResponse(
        request,
        "environment_form.html",
        _ctx(
            request,
            "environments",
            crumbs=[
                {"label": "Overview", "href": "/"},
                {"label": "Environments", "href": "/environments"},
                {"label": key},
            ],
            entry=entry,
            key=key,
            entry_json=json.dumps(entry),
            key_json=json.dumps(key),
            templates=catalog(cfg),
        ),
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    return _TEMPLATES.TemplateResponse(
        request,
        "settings.html",
        _ctx(
            request,
            "settings",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Settings"}],
            cfg=cfg,
        ),
    )


@router.get("/assets", response_class=HTMLResponse)
def assets_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    return _TEMPLATES.TemplateResponse(
        request,
        "assets.html",
        _ctx(
            request,
            "assets",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Assets"}],
            assets=scan_assets(cfg),
            tree=walk_tree(cfg),
        ),
    )


@router.get("/render", response_class=HTMLResponse)
def render_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    ts = store.last_render_time()
    rendered = (
        datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        if ts
        else "Never"
    )
    return _TEMPLATES.TemplateResponse(
        request,
        "render.html",
        _ctx(
            request,
            "render",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Render"}],
            dist_path=str(store.dist_path),
            last_render=rendered,
        ),
    )


@router.get("/preview", response_class=HTMLResponse)
def preview_page(request: Request) -> HTMLResponse:
    return _TEMPLATES.TemplateResponse(
        request,
        "preview.html",
        _ctx(request, "preview", crumbs=[{"label": "Overview", "href": "/"}, {"label": "Preview"}]),
    )


@router.get("/config", response_class=HTMLResponse)
def config_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    return _TEMPLATES.TemplateResponse(
        request,
        "config.html",
        _ctx(
            request,
            "config",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "YAML"}],
            yaml_text=store.read_yaml(),
            backup_text=store.backup_text() or "",
            history=store.list_history(),
        ),
    )


@router.get("/unattended", response_class=HTMLResponse)
def unattended_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    return _TEMPLATES.TemplateResponse(
        request,
        "unattended.html",
        _ctx(
            request,
            "unattended",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Unattended"}],
            files=list_unattended(cfg),
        ),
    )


@router.get("/deploy", response_class=HTMLResponse)
def deploy_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    return _TEMPLATES.TemplateResponse(
        request,
        "deploy.html",
        _ctx(
            request,
            "deploy",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Deploy"}],
            enabled=deploy_enabled(),
            ops=plan_copy(cfg, store),
        ),
    )


@router.get("/status", response_class=HTMLResponse)
def status_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    return _TEMPLATES.TemplateResponse(
        request,
        "status.html",
        _ctx(
            request,
            "status",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Status"}],
            status=run_checks(store),
        ),
    )


@router.get("/fleet", response_class=HTMLResponse)
def fleet_page(request: Request, store: ConfigStore = Depends(get_store)) -> HTMLResponse:
    cfg = store.load()
    return _TEMPLATES.TemplateResponse(
        request,
        "fleet.html",
        _ctx(
            request,
            "fleet",
            crumbs=[{"label": "Overview", "href": "/"}, {"label": "Fleet"}],
            hosts=list_hosts(cfg),
        ),
    )
