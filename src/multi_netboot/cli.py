"""multi-netboot CLI."""

from __future__ import annotations

from pathlib import Path

import typer
import uvicorn

from multi_netboot import __version__
from multi_netboot.audit import log_event
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.control.fleet import daemon_action, daemon_snapshot
from multi_netboot.daemons.bundles import fetch_daemons, fetch_ipxe, load_manifest
from multi_netboot.daemons.supervisor import ControlGated
from multi_netboot.machines import (
    MachineAssignment,
    deploy_machine,
    enlist_machine,
    get_machine,
    load_machines,
    release_machine,
    save_machines,
    validate_against_site,
)
from multi_netboot.mirrors import load_mirror_catalog
from multi_netboot.paths import repo_root
from multi_netboot.profiles import load_profile_defs
from multi_netboot.render import render_site
from multi_netboot.site import default_site, delete_site, list_sites, load_site, save_site

app = typer.Typer(
    no_args_is_help=True,
    help="Multi-Netboot — catalog-driven PXE control plane.",
)
bundles_app = typer.Typer(no_args_is_help=True, help="Pinned SimpleDaemons + iPXE NBPs.")
machines_app = typer.Typer(no_args_is_help=True, help="Machine inventory and deploy/release.")
daemons_app = typer.Typer(no_args_is_help=True, help="Start/stop/reload site SimpleDaemons.")
app.add_typer(bundles_app, name="bundles")
app.add_typer(machines_app, name="machines")
app.add_typer(daemons_app, name="daemons")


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
    machines = load_machines(site)
    try:
        validate_against_site(cfg, machines)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(
        f"OK site={cfg.id} topology={cfg.topology} "
        f"vendors={len(catalogs)} mirrors={len(mirrors.mirrors)} "
        f"profiles={len(profiles)} machines={len(machines)}"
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
    try:
        daemon_action(site, "reload", dry_run=False)
    except ControlGated as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    except PermissionError as exc:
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


@app.command("site-create")
def site_create_cmd(
    site_id: str = typer.Argument(..., help="New site id"),
    label: str | None = typer.Option(None, "--label"),
    topology: str = typer.Option("A", "--topology", "-t"),
    http_base_url: str = typer.Option("http://192.168.50.10/netboot", "--http"),
    next_server: str = typer.Option("192.168.50.10", "--next-server"),
) -> None:
    """Create a site overlay with DHCP/HTTP defaults."""
    if site_id in list_sites():
        raise typer.BadParameter(f"site '{site_id}' already exists")
    if topology not in ("A", "B"):
        raise typer.BadParameter("topology must be A or B")
    site = default_site(
        site_id,
        label=label,
        topology=topology,  # type: ignore[arg-type]
        http_base_url=http_base_url,
        next_server=next_server,
    )
    save_site(site)
    save_machines(site_id, [])
    log_event("site-create", who="cli", site=site_id)
    typer.echo(f"created site {site_id} topology={topology}")


@app.command("site-delete")
def site_delete_cmd(
    site_id: str = typer.Argument(...),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
) -> None:
    """Delete sites/<id>/ including machines.yaml."""
    if not yes:
        raise typer.BadParameter("pass --yes to delete a site overlay")
    delete_site(site_id)
    log_event("site-delete", who="cli", site=site_id)
    typer.echo(f"deleted site {site_id}")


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


@app.command("assets-fetch")
def assets_fetch(
    site: str = typer.Option("lab", "--site", "-s"),
    execute: bool = typer.Option(False, "--execute", help="Download files (default is dry-run)"),
    all_releases: bool = typer.Option(False, "--all", help="Include catalog entries not bound to the site"),
    http_root: Path | None = typer.Option(None, "--http-root"),
) -> None:
    """Plan or fetch staged kernel/initrd for bound catalog entries."""
    from multi_netboot.assets import fetch_assets

    cfg = load_site(site)
    root = http_root or (repo_root() / "var" / "sites" / site / "http-root" / "netboot")
    plans = fetch_assets(
        cfg,
        root,
        dry_run=not execute,
        bound_only=not all_releases,
    )
    typer.echo(f"{len(plans)} files ({'execute' if execute else 'dry-run'}) under {root}")
    for p in plans:
        extra = f" ({p.note})" if p.note else ""
        typer.echo(f"  {p.status} {p.vendor} {p.release} {p.arch} {p.kind}{extra}")


@machines_app.command("list")
def machines_list(
    site: str = typer.Option("lab", "--site", "-s"),
) -> None:
    """List machines for a site."""
    rows = load_machines(site)
    if not rows:
        typer.echo(f"no machines in site {site}")
        return
    for m in rows:
        image = (
            f"{m.assignment.vendor}/{m.assignment.release}/{m.assignment.variant}"
            if m.assignment
            else "-"
        )
        typer.echo(
            f"{m.id}\t{m.hostname}\t{m.mac}\t{m.ipv4 or '-'}\t{m.status}\t{image}"
        )


@machines_app.command("enlist")
def machines_enlist(
    site: str = typer.Option("lab", "--site", "-s"),
    mac: str = typer.Option(..., "--mac"),
    machine_id: str | None = typer.Option(None, "--id"),
    hostname: str | None = typer.Option(None, "--hostname"),
    ipv4: str | None = typer.Option(None, "--ipv4"),
    arch: str = typer.Option("amd64", "--arch"),
    ready: bool = typer.Option(True, "--ready/--new"),
) -> None:
    """Register a MAC. Renders DHCP reservations; does not restart daemons."""
    cfg = load_site(site)
    machines = load_machines(site)
    machine = enlist_machine(
        machines,
        mac=mac,
        hostname=hostname,
        machine_id=machine_id,
        arch=arch,
        ipv4=ipv4,
        ready=ready,
    )
    save_machines(site, machines)
    dest = _runtime(site, None)
    render_site(cfg, dest, who="cli")
    log_event("enlist", who="cli", site=site, detail={"id": machine.id})
    typer.echo(f"enlisted {machine.id} {machine.mac} status={machine.status}")


@machines_app.command("deploy")
def machines_deploy(
    machine_id: str = typer.Argument(..., help="Machine id"),
    site: str = typer.Option("lab", "--site", "-s"),
    vendor: str = typer.Option(...),
    release: str = typer.Option(...),
    variant: str = typer.Option(...),
    instance: str = typer.Option(...),
    arch: str = typer.Option("amd64", "--arch"),
) -> None:
    """Assign an image and mark the machine deploying (MAC-targeted PXE)."""
    cfg = load_site(site)
    machines = load_machines(site)
    machine = get_machine(machines, machine_id)
    deploy_machine(
        machine,
        MachineAssignment(
            vendor=vendor,
            release=release,
            arch=arch,
            variant=variant,
            instance=instance,
        ),
    )
    save_machines(site, machines)
    dest = _runtime(site, None)
    render_site(cfg, dest, who="cli")
    log_event("deploy", who="cli", site=site, detail={"id": machine_id})
    typer.echo(f"deploying {machine.id} -> {vendor} {release} {variant}")


@machines_app.command("release")
def machines_release_cmd(
    machine_id: str = typer.Argument(...),
    site: str = typer.Option("lab", "--site", "-s"),
) -> None:
    """Return a machine to ready and restore the shared PXE menu for its MAC."""
    cfg = load_site(site)
    machines = load_machines(site)
    machine = get_machine(machines, machine_id)
    release_machine(machine)
    save_machines(site, machines)
    dest = _runtime(site, None)
    render_site(cfg, dest, who="cli")
    log_event("release", who="cli", site=site, detail={"id": machine_id})
    typer.echo(f"released {machine.id}")


@machines_app.command("power")
def machines_power_cmd(
    machine_id: str = typer.Argument(...),
    action: str = typer.Argument(..., help="on | off | cycle | status"),
    site: str = typer.Option("lab", "--site", "-s"),
    execute: bool = typer.Option(False, "--execute", help="Send BMC command (needs ALLOW_CONTROL=1)"),
) -> None:
    """Preview or send IPMI/Redfish power against the operator-configured BMC."""
    from multi_netboot.power import power_command
    from multi_netboot.site import load_secrets

    machine = get_machine(load_machines(site), machine_id)
    result = power_command(
        machine,
        action,  # type: ignore[arg-type]
        secrets=load_secrets(site),
        dry_run=not execute,
    )
    typer.echo(result.get("note") or result)


def _print_daemons(payload: dict) -> None:
    procs = payload.get("processes") or []
    if not procs:
        typer.echo(payload.get("note") or "no daemons")
        return
    for p in procs:
        running = "running" if p.get("running") else "stopped"
        pid = p.get("pid") or "-"
        listen = p.get("listen") or "-"
        note = p.get("note") or ""
        typer.echo(f"{p.get('name')}\t{running}\tpid={pid}\t{listen}\t{note}")


@daemons_app.command("status")
def daemons_status_cmd(
    site: str = typer.Option("lab", "--site", "-s"),
) -> None:
    """Show planned SimpleDaemons and whether they are running."""
    snap = daemon_snapshot(site)
    gated = "allowed" if snap.get("control_allowed") else "gated"
    typer.echo(f"site={site} control={gated} via={snap.get('via', 'local')}")
    _print_daemons(snap)


@daemons_app.command("start")
def daemons_start_cmd(
    site: str = typer.Option("lab", "--site", "-s"),
    name: list[str] | None = typer.Option(None, "--name", "-n", help="Daemon name (repeatable)"),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Start planned daemons (requires MULTI_NETBOOT_ALLOW_CONTROL=1 unless --dry-run)."""
    _run_daemon_cmd(site, "start", name, dry_run)


@daemons_app.command("stop")
def daemons_stop_cmd(
    site: str = typer.Option("lab", "--site", "-s"),
    name: list[str] | None = typer.Option(None, "--name", "-n"),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Stop supervised daemons."""
    _run_daemon_cmd(site, "stop", name, dry_run)


@daemons_app.command("reload")
def daemons_reload_cmd(
    site: str = typer.Option("lab", "--site", "-s"),
    name: list[str] | None = typer.Option(None, "--name", "-n"),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Stop then start planned daemons so they pick up generated configs."""
    _run_daemon_cmd(site, "reload", name, dry_run)


def _run_daemon_cmd(site: str, action: str, names: list[str] | None, dry_run: bool) -> None:
    try:
        result = daemon_action(site, action, names=names, dry_run=dry_run)
    except ControlGated as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    except PermissionError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    except (ValueError, RuntimeError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    _print_daemons(result)
