# Topology A lab checklist

Use this when standing up a **dedicated netboot VLAN** where **simple-dhcpd** is the only DHCP server. Config: [configs/lab.yaml](../configs/lab.yaml).

## Network

- [ ] Isolated VLAN or switch (example: VLAN 50, `192.168.50.0/24`).
- [ ] Netboot host at `192.168.50.10` (or edit `http_base_url` / `next_server` in `lab.yaml`).
- [ ] No other DHCP server on the broadcast domain.
- [ ] Firewall allows UDP 67/68, UDP 69, TCP 80 from the client subnet.

## Daemons

- [ ] **simple-dhcpd** installed; will consume `dist/dhcp/multiboot-dhcp.yaml`.
- [ ] **simple-tftpd** installed; root `/var/tftp` (or match `tftp.root_directory`).
- [ ] **simple-httpd** installed; will consume `dist/http/multiboot-httpd.yaml` and serve `/srv/http/netboot/`.
- [ ] systemd units from [examples/systemd/](../examples/systemd/) (all three daemons) enabled after configs are in place.

## iPXE NBPs (TFTP)

Place these in the TFTP root (names must match DHCP `bootfile_*`):

- [ ] `undionly.kpxe` — BIOS (from [ipxe.org](https://ipxe.org/) or a trusted build).
- [ ] `ipxe.efi` — UEFI x64.
- [ ] Generated `boot.ipxe` chain stub (`dist/tftp-root/boot.ipxe`) if you use `tftp_chain_boot: true`.

## Render and deploy

```bash
.venv/bin/multiboot validate -c configs/lab.yaml
.venv/bin/multiboot render -c configs/lab.yaml -o ./dist
```

- [ ] Copy `dist/http/multiboot-httpd.yaml` to `/etc/simple-httpd/netboot.yaml`.
- [ ] Copy `dist/http/netboot/` into the simple-httpd document root (e.g. `/srv/http/netboot/`).
- [ ] Copy `dist/dhcp/multiboot-dhcp.yaml` to `/etc/simple-dhcpd/netboot.yaml`.
- [ ] Copy `dist/tftp/multiboot-tftpd.json` to `/etc/simple-tftpd/netboot.json`.
- [ ] Copy `dist/tftp-root/boot.ipxe` into `/var/tftp/` alongside the NBPs.

## Stage lab assets (HTTP)

See [asset-staging.md](asset-staging.md). Minimum for this checklist:

- [ ] `assets/debian/vmlinuz` and `assets/debian/initrd.gz` (Debian netinst extract).
- [ ] `unattended/preseed/debian.cfg` (copy from [examples/http-root/netboot/unattended/preseed/](../examples/http-root/netboot/unattended/preseed/)).
- [ ] `assets/clonezilla/vmlinuz` and `assets/clonezilla/initrd.img`.

```bash
curl -sfI http://192.168.50.10/netboot/boot.ipxe
curl -sfI http://192.168.50.10/netboot/menu.ipxe
python3 scripts/verify-http-range.py http://192.168.50.10/netboot/assets/debian/vmlinuz
```

## PXE tests

| Step | BIOS VM | UEFI VM |
|------|---------|---------|
| DHCP lease + bootfile (`undionly.kpxe` / `ipxe.efi`) | [ ] | [ ] |
| TFTP NBP loads | [ ] | [ ] |
| HTTP menu appears | [ ] | [ ] |
| Debian installer fetches preseed | [ ] | [ ] |
| Clonezilla kernel+initrd boots | [ ] | [ ] |

UEFI Secure Boot: disable in the lab, or use a signed loader. memdisk ISO entries are BIOS-only; this lab config does not use memdisk.

## If something fails

- No boot filename: another DHCP server on the segment, or PXE keys not applied — check `dist/dhcp/multiboot-dhcp.yaml` for `next_server` and option 66/67.
- TFTP timeout: UDP 69, `next_server` IP, filename spelling.
- Menu 404: `http_base_url` does not match simple-httpd layout.
- Debian ignores preseed: URL in `cmdline` must be reachable from the **installer** (not only from iPXE).
