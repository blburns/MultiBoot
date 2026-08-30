# MultiBoot

**MultiBoot** documents and configures a **network boot (PXE → iPXE → HTTP)** pipeline for multiboot menus and OS installers. It integrates SimpleDaemons:

| Component | Repository | Role |
|-----------|------------|------|
| **simple-dhcpd** | [SimpleDaemons/simple-dhcpd](https://github.com/SimpleDaemons/simple-dhcpd) | DHCP leases and **PXE boot parameters** (TFTP server + boot filename). |
| **simple-tftpd** | [SimpleDaemons/simple-tftpd](https://github.com/SimpleDaemons/simple-tftpd) | **TFTP** — serves small **iPXE** network boot programs (NBPs). |
| **simple-httpd** | [SimpleDaemons/simple-httpd](https://github.com/SimpleDaemons/simple-httpd) | **HTTP** — iPXE scripts, kernels, initrds, WIMs, unattended files. |
| **simple-sftpd** | [SimpleDaemons/simple-sftpd](https://github.com/SimpleDaemons/simple-sftpd) | **FTP/FTPS** — operator upload of assets (not a PXE path). |

MultiBoot does **not** ship those daemons. It **renders** configs and menus from one **multiboot.yaml**. Stack map: [docs/simpledaemons.md](docs/simpledaemons.md).

## Quick start checklist

1. **Network** — Isolated VLAN with **simple-dhcpd** ([docs/lab-checklist.md](docs/lab-checklist.md)) **or** existing DHCP + proxy ([docs/coexistence-dhcp.md](docs/coexistence-dhcp.md)).
2. **simple-tftpd** — Install iPXE NBPs under the TFTP root ([docs/tftp-layout.md](docs/tftp-layout.md)).
3. **simple-dhcpd** (Topology A) — Rendered YAML includes **next-server**, options **66/67**, and BIOS vs UEFI **classes** ([docs/dhcp-pxe.md](docs/dhcp-pxe.md)).
4. **simple-httpd** — Deploy `dist/http/multiboot-httpd.yaml` and `dist/http/netboot/` ([docs/integration-simple-httpd.md](docs/integration-simple-httpd.md)).
5. **Assets** — Stage kernels, WinPE, and unattended files ([docs/asset-staging.md](docs/asset-staging.md)).
6. **iPXE** — First script chains to `http://<your-http-server>/netboot/boot.ipxe`.

## Documentation

| Doc | Purpose |
|-----|---------|
| [docs/simpledaemons.md](docs/simpledaemons.md) | How MultiBoot maps onto dhcpd + tftpd + httpd. |
| [docs/architecture.md](docs/architecture.md) | End-to-end flow, ports, deployment topologies. |
| [docs/lab-checklist.md](docs/lab-checklist.md) | Topology A lab: daemons, NBPs, Debian + Clonezilla. |
| [docs/coexistence-dhcp.md](docs/coexistence-dhcp.md) | Topology B: router options and proxy DHCP. |
| [docs/asset-staging.md](docs/asset-staging.md) | Extract K+I, wimboot layout, checksums. |
| [docs/production-checklist.md](docs/production-checklist.md) | Production deploy, Range check, monitoring. |
| [docs/integration-simple-httpd.md](docs/integration-simple-httpd.md) | Contract between MultiBoot assets and **simple-httpd**. |
| [docs/dhcp-pxe.md](docs/dhcp-pxe.md) | DHCP / PXE options and **simple-dhcpd** examples. |
| [docs/tftp-layout.md](docs/tftp-layout.md) | TFTP directory layout and **simple-tftpd** notes. |
| [docs/ipxe-menus.md](docs/ipxe-menus.md) | iPXE menu patterns and HTTP chaining. |
| [docs/installable-systems.md](docs/installable-systems.md) | Reference list: Linux, BSD, Windows, recovery/imaging tools. |
| [docs/booting-isos.md](docs/booting-isos.md) | Booting from ISOs (memdisk, kernel+initrd, WinPE/wimboot, limits). |
| [docs/app.md](docs/app.md) | **multiboot** Python app: structure, CLI, output layout. |
| [docs/dashboard.md](docs/dashboard.md) | AdminLTE UI + `/api/v1` for settings and boot environments. |

## Application (multiboot CLI)

From the repo root:

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
# Lab (Topology A): Debian + Clonezilla
.venv/bin/multiboot validate -c configs/lab.yaml
.venv/bin/multiboot render -c configs/lab.yaml -o ./dist
# Mixed Linux + WinPE + rescue: configs/mixed-install.yaml
# Existing DHCP (no dhcp: block): configs/topology-b.yaml
# Dashboard (AdminLTE + API):
.venv/bin/multiboot serve -c configs/lab.yaml -o ./dist --port 8080
```

Then deploy all three daemon configs plus the HTTP/TFTP file trees (see [docs/simpledaemons.md](docs/simpledaemons.md)).

## Examples

- [configs/lab.yaml](configs/lab.yaml) — Topology A lab menu (Debian + Clonezilla).
- [configs/mixed-install.yaml](configs/mixed-install.yaml) — Linux, WinPE, rescue, netboot.xyz.
- [examples/dnsmasq-proxy-dhcp.conf](examples/dnsmasq-proxy-dhcp.conf) — Topology B proxy DHCP.
- [examples/simple-dhcpd-pxe.yaml](examples/simple-dhcpd-pxe.yaml) — simple-dhcpd PXE subnet.
- [examples/simple-httpd-netboot.yaml](examples/simple-httpd-netboot.yaml) — simple-httpd document root.
- [examples/simple-tftpd-netboot.json](examples/simple-tftpd-netboot.json) — simple-tftpd NBP allowlist.
- [examples/http-root/](examples/http-root/) — Static tree, snippets, unattended stubs.
- [scripts/verify-http-range.py](scripts/verify-http-range.py) — Check HTTP Range (206) on a staged file.
- [examples/systemd/](examples/systemd/) — Unit template notes for dhcp + tftpd.

## License

Documentation and example configs in this repository are provided for use with your deployment. Add a `LICENSE` file if you publish the repo publicly.
