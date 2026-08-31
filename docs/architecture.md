# Architecture

Multi-Netboot splits **catalog**, **profiles**, and **sites**. It does not mix boot menu, daemon listen config, asset paths, and fleet in one YAML document.

```
Control plane (AdminLTE + API)
  catalog YAML ──► nested iPXE compiler ──► HTTP netboot tree
  profile templates ──► unattended files ─┘
  machines.yaml ──► by-mac scripts, reservations, per-machine unattended
        │
        │ apply (explicit)
        ▼
Site agent
  simple-dhcpd (topology A only; MAC reservations from machines)
  simple-tftpd
  simple-httpd
  simple-sftpd (operator upload, optional)
```

Firmware PXE talks DHCP + TFTP. iPXE then chains to HTTP `boot.ipxe`, which tries `by-mac/${mac:hexhyp}.ipxe` and falls back to the nested vendor menu.

## Topology

| Flag | DHCP | Typical use |
|------|------|-------------|
| **A** | This site runs `simple-dhcpd` (option 93 BIOS/UEFI) | Isolated lab VLAN |
| **B** | Existing DHCP: set next-server / options 66+67 (or proxy DHCP) | Shared enterprise subnet |

Proxy DHCP is documented, not reimplemented.

## Mirrors and payloads

Mirror IDs live in `data/mirrors.yaml` and are bound per site (`mirror_map`). Staging copies **kernel + initrd** into `assets/<vendor>/<version>/<arch>/`. Package payloads stay on the mirror (`deb.debian.org`, on-prem apt cache, `inst.repo=`). Air-gap mirrors use type `http_tree`.

## Secrets

`sites/<id>/secrets.yaml` is gitignored (password hashes, SSH keys). Templates receive `{{ secrets.* }}` and `{{ mirror.host }}` / `{{ mirror.path }}`.

## Control

The AdminLTE UI and `/api/v1` write the same YAML the renderer reads:

- `POST/PUT/DELETE /api/v1/catalog[/{vendor}]` — vendor catalogs under `data/catalogs/`
- `PUT/DELETE /api/v1/mirrors/{id}` — `data/mirrors.yaml`
- `POST/PUT/DELETE /api/v1/profiles[/{id}]` — library YAML + `.j2` templates
- `POST/PUT/DELETE /api/v1/sites[/{id}]` — site overlays; `PUT .../bindings` and profile instances
- `GET /sites/{id}` — site hub (network, PXE offers, machines, publish)

- `MULTI_NETBOOT_TOKEN` — API and agent header `X-Multi-Netboot-Token`
- `MULTI_NETBOOT_ALLOW_CONTROL=1` — start/stop/reload bundled `simple-*` daemons (Fleet, Apply, CLI `daemons`)
- PID files: `var/sites/<id>/pids/` so the control plane and site agent track the same processes
- Audit log: `var/audit.jsonl`

See [docs/machines.md](machines.md) for inventory, MAC-targeted PXE, deploy/release, and BMC power.

Follow-on (not v1): WinPE, Secure Boot iPXE, full local repos, RBAC/LDAP, auto-restart on save, MAAS commissioning images, fabrics/VLAN UI.
