#!/usr/bin/env python3
"""Run Multi-Netboot: control plane UI plus the site agent.

Prefers the project ``venv/`` interpreter (not ``.venv``).

    ./venv/bin/python run.py
    make run
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PYTHON = ROOT / "venv" / "bin" / "python"


def _reexec_venv() -> None:
    if not VENV_PYTHON.is_file():
        sys.stderr.write(
            "venv/ is missing. Create it and install the package:\n"
            "  make install\n"
        )
        raise SystemExit(2)
    wanted = VENV_PYTHON.resolve()
    current = Path(sys.executable).resolve()
    if current != wanted:
        os.execv(str(wanted), [str(wanted), *sys.argv])


def _prepare_path() -> None:
    src = ROOT / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the Multi-Netboot control plane and/or site agent.",
    )
    parser.add_argument("--site", "-s", default=os.environ.get("SITE", "lab"))
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--control-port", type=int, default=int(os.environ.get("CONTROL_PORT", "8743")))
    parser.add_argument("--agent-port", type=int, default=int(os.environ.get("AGENT_PORT", "8744")))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--control-only",
        action="store_true",
        help="AdminLTE + API only (no site agent)",
    )
    mode.add_argument(
        "--agent-only",
        action="store_true",
        help="Site agent only (no control plane)",
    )
    parser.add_argument(
        "--skip-render",
        action="store_true",
        help="Do not validate/render before listening",
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Auto-reload (single-service mode only)",
    )
    return parser.parse_args(argv)


def _validate_and_render(site_id: str) -> None:
    from multi_netboot.catalog.load import load_catalogs
    from multi_netboot.mirrors import load_mirror_catalog
    from multi_netboot.paths import repo_root
    from multi_netboot.profiles import load_profile_defs
    from multi_netboot.render import render_site
    from multi_netboot.site import load_site

    catalogs = load_catalogs()
    mirrors = load_mirror_catalog()
    profiles = load_profile_defs()
    site = load_site(site_id)
    for key, mid in site.mirror_map.items():
        if mid not in mirrors.mirrors:
            raise SystemExit(f"site mirror_map {key}={mid} is not a known mirror")
    for inst in site.profile_instances.values():
        if inst.profile not in profiles:
            raise SystemExit(f"unknown profile '{inst.profile}'")
    dest = repo_root() / "var" / "sites" / site.id
    written = render_site(site, dest, who="run.py")
    print(
        f"validated {site.id} (topology {site.topology}, "
        f"{len(catalogs)} vendors, {len(profiles)} profiles)"
    )
    print(f"rendered {len(written)} paths under {dest}")


async def _serve(configs: list) -> None:
    import uvicorn

    servers = []
    for i, config in enumerate(configs):
        server = uvicorn.Server(config)
        if i > 0:
            server.install_signal_handlers = False
        servers.append(server)
    await asyncio.gather(*(server.serve() for server in servers))


def main(argv: list[str] | None = None) -> int:
    _reexec_venv()
    _prepare_path()
    args = parse_args(argv)
    run_control = not args.agent_only
    run_agent = not args.control_only

    if args.reload and run_control and run_agent:
        sys.stderr.write("--reload requires --control-only or --agent-only\n")
        return 2

    if not args.skip_render:
        try:
            _validate_and_render(args.site)
        except FileNotFoundError as exc:
            sys.stderr.write(f"{exc}\n")
            return 1

    import uvicorn
    from multi_netboot.agent import create_agent
    from multi_netboot.control.app import create_app
    from multi_netboot.site import load_site

    print("Multi-Netboot")
    configs = []
    if run_control:
        url = f"http://{args.host}:{args.control_port}"
        print(f"  control  {url}")
        if args.reload:
            uvicorn.run(
                "multi_netboot.control.app:create_app",
                factory=True,
                host=args.host,
                port=args.control_port,
                reload=True,
                reload_dirs=[str(ROOT / "src")],
            )
            return 0
        configs.append(
            uvicorn.Config(create_app(), host=args.host, port=args.control_port, log_level="info")
        )
    if run_agent:
        site = load_site(args.site)
        url = f"http://{args.host}:{args.agent_port}"
        print(f"  agent    {url}  (site={site.id}, topology={site.topology})")
        if args.reload:
            os.environ["MULTI_NETBOOT_SITE"] = args.site
            uvicorn.run(
                "run:_agent_app",
                factory=True,
                host=args.host,
                port=args.agent_port,
                reload=True,
                reload_dirs=[str(ROOT / "src")],
            )
            return 0
        configs.append(
            uvicorn.Config(
                create_agent(site),
                host=args.host,
                port=args.agent_port,
                log_level="info",
            )
        )
    print("Ctrl-C to stop")
    try:
        asyncio.run(_serve(configs))
    except KeyboardInterrupt:
        print("\nstopped")
    except SystemExit:
        return 1
    return 0


def _agent_app():
    """Factory for ``--reload --agent-only``."""
    from multi_netboot.agent import create_agent
    from multi_netboot.site import load_site

    return create_agent(load_site(os.environ.get("MULTI_NETBOOT_SITE", "lab")))


if __name__ == "__main__":
    raise SystemExit(main())
