"""multi-netboot CLI."""

from __future__ import annotations

from pathlib import Path

import typer
import uvicorn

from multi_netboot import __version__
from multi_netboot.audit import log_event
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.daemons.bundles import fetch_daemons, fetch_ipxe, load_manifest
from multi_netboot.daemons.supervisor import ControlGated, Supervisor
from multi_netboot.mirrors import load_mirror_catalog
from multi_netboot.paths import repo_root
from multi_netboot.profiles import load_profile_defs
from multi_netboot.render import render_site
from multi_netboot.site import list_sites, load_site

app = typer.Typer(
    no_args_is_help=True,
    help="Multi-Netboot — catalog-driven PXE control plane.",
)
bundles_app = typer.Typer(no_args_is_help=True, help="Pinned SimpleDaemons + iPXE NBPs.")
app.add_typer(bundles_app, name="bundles")


def _runtime(site_id: str, output: Path | None) -> Path:
    return output or (repo_root() / "var" / "sites" / site_id)


@app.command()
def version() -> None:
    """Print version."""
    typer.echo(__version__)


@app.command()
def validate(
    site: str = typer.Option("lab", "--site", "-s", help="Site id under sites/"),
) -> None:
    """Validate catalogs, mirrors, profiles, and a site overlay."""
    catalogs = load_catalogs()
    mirrors = load_mirror_catalog()
    profiles = load_profile_defs()
    cfg = load_site(site)
    for key, mid in cfg.mirror_map.items():
        if mid not in mirrors.mirrors:
            raise typer.BadParameter(f"site mirror_map {key}={mid} is not a known mirror")
    for inst in cfg.profile_instances.values():
        if inst.profile not in profiles:
            raise typer.BadParameter(f"unknown profile '{inst.profile}'")
    typer.echo(
        f"OK site={cfg.id} topology={cfg.topology} "
        f"vendors={len(catalogs)} mirrors={len(mirrors.mirrors)} profiles={len(profiles)}"
    )


@app.command()
def render(
    site: str = typer.Option("lab", "--site", "-s"),
    output: Path | None = typer.Option(None, "--output", "-o", help="Runtime dir"),
) -> None:
    """Write generated daemon configs, nested iPXE, and unattended files."""
    cfg = load_site(site)
    dest = _runtime(site, output)
    written = render_site(cfg, dest, who="cli")
    log_event("render", who="cli", site=site, detail={"files": len(written)})
    typer.echo(f"Wrote {len(written)} paths under {dest}")


@app.command()
def apply(
    site: str = typer.Option("lab", "--site", "-s"),
    output: Path | None = typer.Option(None, "--output", "-o"),
    restart: bool = typer.Option(
        False,
        "--restart",
        help="Reload daemons (requires MULTI_NETBOOT_ALLOW_CONTROL=1)",
    ),
) -> None:
    """Render, then optionally restart supervised daemons. Never auto-restarts on save."""
    cfg = load_site(site)
    dest = _runtime(site, output)
    written = render_site(cfg, dest, who="cli")
    log_event("apply", who="cli", site=site, detail={"files": len(written), "restart": restart})
    typer.echo(f"Rendered {len(written)} paths under {dest}")
    if not restart:
        typer.echo("Daemons not restarted (pass --restart with MULTI_NETBOOT_ALLOW_CONTROL=1).")
        return
    sup = Supervisor(cfg, dest)
    try:
        sup.reload()
    except ControlGated as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo("Daemons reloaded.")


@bundles_app.command("fetch")
def bundles_fetch(
    platform: str | None = typer.Option(None, "--platform", "-p"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    ipxe: bool = typer.Option(True, "--ipxe/--no-ipxe"),
    daemons: bool = typer.Option(True, "--daemons/--no-daemons"),
) -> None:
    """Download iPXE NBPs and copy pinned simple-* binaries into bundles/."""
    manifest = load_manifest()
    if ipxe:
        for line in fetch_ipxe(manifest, dry_run=dry_run):
            typer.echo(line)
    if daemons:
        for line in fetch_daemons(manifest, platform, dry_run=dry_run):
            typer.echo(line)


@app.command()
def agent(
    site: str = typer.Option("lab", "--site", "-s"),
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8744, "--port"),
) -> None:
    """Run the site agent HTTP API (status + apply)."""
    cfg = load_site(site)
    from multi_netboot.agent import create_agent

    uvicorn.run(create_agent(cfg), host=host, port=port)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8743, "--port"),
) -> None:
    """Run the control-plane AdminLTE UI + API."""
    from multi_netboot.control.app import create_app

    uvicorn.run(create_app(), host=host, port=port)


@app.command("sites")
def sites_cmd() -> None:
    """List site ids."""
    for name in list_sites():
        typer.echo(name)


@app.command("assets-status")
def assets_status(
    site: str = typer.Option("lab", "--site", "-s"),
    http_root: Path | None = typer.Option(
        None, "--http-root", help="Rendered http-root/netboot directory"
    ),
) -> None:
    """Report whether staged kernel/initrd files exist (offline checksums)."""
    from multi_netboot.assets import expected_assets, scan_http_tree

    cfg = load_site(site)
    root = http_root or (repo_root() / "var" / "sites" / site / "http-root" / "netboot")
    rows = scan_http_tree(cfg, root) if root.is_dir() else expected_assets(cfg)
    ready = sum(1 for r in rows if r.ready)
    typer.echo(f"{ready}/{len(rows)} asset pairs ready under {root}")
    for r in rows:
        mark = "ok" if r.ready else "missing"
        typer.echo(f"  {mark} {r.vendor} {r.release} {r.arch} {r.staged_kernel}")
