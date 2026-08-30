"""MultiBoot CLI."""

from __future__ import annotations

from pathlib import Path

import typer

from multiboot import __version__
from multiboot.load import load_config
from multiboot.render.all import render_all

app = typer.Typer(
    no_args_is_help=True,
    help="Generate netboot configs for simple-dhcpd, simple-tftpd, simple-httpd, and simple-sftpd.",
)


def _example_config_path() -> Path:
    data = Path(__file__).resolve().parent / "data" / "multiboot.example.yaml"
    if data.is_file():
        return data
    return Path(__file__).resolve().parent.parent / "multiboot" / "data" / "multiboot.example.yaml"


@app.callback()
def main() -> None:
    pass


@app.command()
def version() -> None:
    """Print version."""
    typer.echo(__version__)


@app.command("init")
def cmd_init(
    output: Path = typer.Option(
        Path("multiboot.yaml"),
        "--output",
        "-o",
        help="Write example config to this path",
    ),
    force: bool = typer.Option(False, "--force", "-f", help="Overwrite existing file"),
) -> None:
    """Write an example multiboot.yaml (merge with your network)."""
    if output.exists() and not force:
        typer.echo(f"Refusing to overwrite {output} (use --force)", err=True)
        raise typer.Exit(1)
    src = _example_config_path()
    if not src.is_file():
        typer.echo(f"Missing bundled example: {src}", err=True)
        raise typer.Exit(1)
    output.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    typer.echo(f"Wrote {output}")


@app.command()
def validate(
    config: Path = typer.Option(
        Path("multiboot.yaml"),
        "--config",
        "-c",
        exists=True,
        dir_okay=False,
        readable=True,
    ),
) -> None:
    """Validate multiboot.yaml."""
    load_config(config)
    typer.echo("OK")


@app.command()
def render(
    config: Path = typer.Option(
        Path("multiboot.yaml"),
        "--config",
        "-c",
        exists=True,
        dir_okay=False,
        readable=True,
    ),
    output: Path = typer.Option(
        Path("dist"),
        "--output",
        "-o",
        help="Output directory (http/, dhcp/, tftp/, tftp-root/, sftp/)",
    ),
) -> None:
    """Render iPXE, optional DHCP YAML, TFTP JSON, and TFTP chain script."""
    cfg = load_config(config)
    render_all(cfg, output)
    typer.echo(f"Rendered to {output.resolve()}/")
    typer.echo("  http/netboot/boot.ipxe menu.ipxe")
    if cfg.http is not None:
        typer.echo("  http/multiboot-httpd.yaml")
    if cfg.dhcp:
        typer.echo("  dhcp/multiboot-dhcp.yaml")
    if cfg.tftp:
        typer.echo("  tftp/multiboot-tftpd.json")
    if cfg.sftp:
        typer.echo("  sftp/multiboot-sftpd.yaml")
    if cfg.tftp_chain_boot:
        typer.echo("  tftp-root/boot.ipxe")


@app.command()
def serve(
    config: Path = typer.Option(
        Path("multiboot.yaml"),
        "--config",
        "-c",
        exists=True,
        dir_okay=False,
        readable=True,
    ),
    output: Path = typer.Option(
        Path("dist"),
        "--output",
        "-o",
        help="Render output directory",
    ),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind address"),
    port: int = typer.Option(8080, "--port", help="Bind port"),
    token: str | None = typer.Option(
        None,
        "--token",
        envvar="MULTIBOOT_TOKEN",
        help="Optional API token (X-Multiboot-Token header)",
    ),
) -> None:
    """Run the AdminLTE dashboard and /api/v1."""
    import os

    import uvicorn

    from multiboot.dashboard.app import create_app
    from multiboot.store import ConfigStore

    os.environ.setdefault("MULTIBOOT_CONFIG", str(config.resolve()))
    os.environ.setdefault("MULTIBOOT_DIST", str(output.resolve()))
    if token:
        os.environ["MULTIBOOT_TOKEN"] = token

    store = ConfigStore(config_path=config, dist_path=output)
    app = create_app(store)
    typer.echo(f"Dashboard: http://{host}:{port}/")
    typer.echo(f"API docs: http://{host}:{port}/docs")
    uvicorn.run(app, host=host, port=port, log_level="info")


def run() -> None:
    app()


if __name__ == "__main__":
    app()
