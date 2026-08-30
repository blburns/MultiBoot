# Architecture

## Goal

Clients **network-boot** into an **iPXE** environment, then load a **multiboot menu** and OS payloads over **HTTP**. Small bootloaders use **TFTP**; large assets use **HTTP**.

## Components

```text
┌─────────────┐     DHCP (67/udp)      ┌─────────────────┐
│   Client    │ ◄────────────────────► │  simple-dhcpd   │
│  (firmware) │                        └─────────────────┘
└──────┬──────┘
       │ TFTP (69/udp) — iPXE NBP only
       ▼
┌─────────────────┐
│  simple-tftpd   │
└─────────────────┘

┌─────────────┐     HTTP (80/tcp, etc.) ┌─────────────────┐
│   iPXE      │ ◄──────────────────────► │  simple-httpd   │
│  (runtime)  │   scripts, vmlinuz,     │  (static files) │
│             │   initrd, squashfs…     └─────────────────┘
└─────────────┘
```

1. **Firmware PXE** performs DHCP and receives **SIADDR/next-server** and **boot filename**.
2. Client downloads the **boot filename** from **TFTP** (typically `undionly.kpxe` or `ipxe.efi`).
3. **iPXE** runs and fetches **`boot.ipxe`** (and follow-on scripts/assets) from **simple-httpd**.

## Ports and protocols

| Service | Protocol | Port | Daemon |
|---------|----------|------|--------|
| DHCP | UDP | 67 (server), 68 (client) | simple-dhcpd |
| TFTP | UDP | 69 | simple-tftpd |
| HTTP | TCP | 80 (or configured) | simple-httpd |
| FTP/FTPS (ops) | TCP | 21 (or configured) | simple-sftpd (optional) |

Ensure host firewalls and switches allow these between clients and servers.

## Topology options

### A — Dedicated netboot segment (recommended for labs)

- **simple-dhcpd** is the **only** DHCP server on that broadcast domain.
- One host (or VM) can run **simple-dhcpd**, **simple-tftpd**, **simple-httpd**, and optionally **simple-sftpd** on the same IP for simplest routing of `next-server` and menu URLs.

### B — Existing router DHCP

- The **router** still hands out leases. PXE boot usually requires either:
  - **DHCP options** on the router for **next-server** + **bootfile** (if supported), or
  - **ip-helper** / **DHCP relay** plus a **PXE-capable** DHCP path, or
  - **Proxy DHCP** — see [coexistence-dhcp.md](coexistence-dhcp.md) and [examples/dnsmasq-proxy-dhcp.conf](../examples/dnsmasq-proxy-dhcp.conf).

Document your router’s limits; many home routers cannot set per-architecture boot files. For Topology B, omit `dhcp:` from `multiboot.yaml` ([configs/topology-b.yaml](../configs/topology-b.yaml)).

### C — Split servers

- TFTP on one IP, HTTP on another: iPXE entry script must use an **explicit HTTP base URL** (not assume TFTP server IP equals HTTP server IP).

## Same host vs split host

| Layout | DHCP `next-server` | HTTP menu URL |
|--------|--------------------|---------------|
| Same IP for TFTP + HTTP | TFTP server IP | `http://<that-ip>/netboot/...` |
| HTTP on different host | Still TFTP IP for NBP | `http://<http-host>/netboot/...` |

## Security notes (high level)

- **Netboot segment** should be treated as **high trust** for booting: anyone who can DHCP + reach TFTP/HTTP can boot arbitrary environments you expose.
- Restrict **simple-tftpd** to read-only and minimal file types ([tftp-layout.md](tftp-layout.md)).
- **simple-httpd**: disable directory listing; do not expose management interfaces on the same URL space without auth.
- **UEFI Secure Boot** may reject unsigned **ipxe.efi**; lab setups often disable SB or use vendor-specific signed loaders.

## Further reading

- [simpledaemons.md](simpledaemons.md) — simple-dhcpd + simple-tftpd + simple-httpd + optional simple-sftpd.
- [lab-checklist.md](lab-checklist.md) — Topology A deploy and PXE tests.
- [coexistence-dhcp.md](coexistence-dhcp.md) — Topology B (router / proxy DHCP).
- [asset-staging.md](asset-staging.md) — Kernels, WinPE, unattended files.
- [production-checklist.md](production-checklist.md) — Hardening and monitoring.
- [integration-simple-httpd.md](integration-simple-httpd.md) — HTTP contract.
- [dhcp-pxe.md](dhcp-pxe.md) — PXE-related DHCP options.
- [tftp-layout.md](tftp-layout.md) — TFTP content.
- [ipxe-menus.md](ipxe-menus.md) — Menu and chain loading.
