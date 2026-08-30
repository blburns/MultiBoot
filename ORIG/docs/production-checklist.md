# Production checklist and monitoring

Use after the [lab checklist](lab-checklist.md) works. Mixed menu: [configs/mixed-install.yaml](../configs/mixed-install.yaml). Topology B: [coexistence-dhcp.md](coexistence-dhcp.md).

## Network and isolation

- [ ] Install VLAN does not freely route to production management without ACLs.
- [ ] Only intended clients can reach TFTP (UDP 69) and HTTP (TCP 80/443).
- [ ] Topology A: simple-dhcpd is the sole DHCP server on the segment.
- [ ] Topology B: lease DHCP and PXE path documented; simple-dhcpd **not** competing for leases.

## Generated configs

```bash
multiboot validate -c configs/mixed-install.yaml
multiboot render -c configs/mixed-install.yaml -o ./dist
```

- [ ] `dist/dhcp/multiboot-dhcp.yaml` has active `next_server`, option 66/67, and `classes` for BIOS/UEFI.
- [ ] `menu.ipxe` lists only assets you have staged (disable or `echo` unfinished entries).
- [ ] TFTP root contains matching `undionly.kpxe` / `ipxe.efi` plus optional `boot.ipxe`.

## HTTP

- [ ] Directory listing off.
- [ ] `GET /netboot/boot.ipxe` and `/netboot/menu.ipxe` return 200.
- [ ] Range support for large files:

```bash
python3 scripts/verify-http-range.py http://192.168.50.10/netboot/assets/winpe/boot.wim
```

- [ ] Unattended files (`preseed`, `autoinstall`, `kickstart`, `unattend.xml`) have production identity, disk, and **no leftover lab passwords**. Restrict `/unattended/` if they contain secrets.

## Firmware matrix

| Check | BIOS | UEFI |
|-------|------|------|
| Correct NBP | [ ] | [ ] |
| Menu | [ ] | [ ] |
| Linux K+I install | [ ] | [ ] |
| WinPE wimboot | [ ] | [ ] |
| memdisk ISO | [ ] | skip (expected fail) |
| Secure Boot policy documented | n/a | [ ] |

## Monitoring during installs

| Source | What to watch |
|--------|----------------|
| simple-dhcpd log / journal | DISCOVER/OFFER/ACK, option 67 chosen |
| simple-tftpd log | GET of `.kpxe` / `.efi` (no writes) |
| simple-httpd access log | `boot.ipxe`, `menu.ipxe`, kernel, initrd, WIM |
| Switch / firewall | UDP 67/69 and TCP 80 from client VLAN |

Example follow:

```bash
journalctl -u simple-dhcpd-netboot -u simple-tftpd-netboot -u simple-httpd-netboot -f
```

A successful BIOS boot typically shows: DHCP ACK → TFTP `undionly.kpxe` → HTTP `boot.ipxe` → `menu.ipxe` → `assets/.../vmlinuz`.

## Operational notes

- Recheck [asset-staging.md](asset-staging.md) checksums after every media refresh.
- Proxy DHCP example: [examples/dnsmasq-proxy-dhcp.conf](../examples/dnsmasq-proxy-dhcp.conf).
- Treat the netboot segment as high trust for booting ([architecture.md](architecture.md)).
