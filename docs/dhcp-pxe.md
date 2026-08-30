# DHCP and PXE (simple-dhcpd)

PXE boot requires the DHCP **OFFER/ACK** to tell the client:

1. **Where to fetch the boot file** — traditionally **SIADDR** (“next server”) or DHCP **option 66** (TFTP server name).
2. **Which file to fetch** — DHCP **file** field or **option 67** (bootfile name).

Firmware then uses **TFTP** to download that file (your **iPXE** NBP).

## Firmware differences

| Client | Typical boot filename |
|--------|------------------------|
| Legacy BIOS (PCBIOS) | `undionly.kpxe` or `ipxe.pxe` / `netboot.xyz-undionly.kpxe` |
| UEFI x64 | `ipxe.efi`, `snponly.efi`, or distro-specific `.efi` NBP |

You often need **different filenames** for BIOS vs UEFI. DHCP servers match **vendor class**, **user class**, or **client architecture** (option 93) to select options. Consult **simple-dhcpd** documentation for the exact keys for:

- Global / subnet **next-server** (or SIADDR)
- **bootfile** / option 67
- **Per-class or per-host overrides**

`multiboot render` writes **active** PXE keys into `dist/dhcp/multiboot-dhcp.yaml`:

- `next_server` / `siaddr` — TFTP IP
- `bootfile` plus DHCP **option 66** (TFTP server name) and **option 67** (bootfile)
- `classes[]` matching **option 93** (0 = BIOS → `bootfile_bios`, 7 = UEFI x64 → `bootfile_uefi`)

Override `dhcp.pxe.arch_rules` in YAML if you need extra architectures (EFI IA32 = 6, ARM64 = 11). If a simple-dhcpd build ignores `classes`, clients still receive the default `bootfile` (controlled by `dhcp.pxe.default_arch`).

See [examples/simple-dhcpd-pxe.yaml](../examples/simple-dhcpd-pxe.yaml) and [configs/lab.yaml](../configs/lab.yaml).

## RFC reference (conceptual)

- **Option 66** — Boot Server Host Name (often TFTP server IP as string).
- **Option 67** — Bootfile name.
- DHCP packet fields **siaddr** and **file** are the classic PXE carriers; many servers map “next server” + “filename” to these.

## simple-dhcpd checklist

- [ ] **Subnet** matches your netboot LAN (network, pool range, gateway, DNS).
- [ ] **next-server** (or equivalent) = IP of host running **simple-tftpd**.
- [ ] **bootfile** / option 67 = iPXE NBP path **as seen by TFTP** (e.g. `undionly.kpxe` / `ipxe.efi`).
- [ ] BIOS vs UEFI classes (option 93) match the NBPs you placed in the TFTP root.
- [ ] If TFTP and DHCP are on different IPs, **next-server** must be the **TFTP** listener IP.
- [ ] No duplicate DHCP server on the same broadcast domain unless you intentionally use proxy/helper DHCP ([coexistence-dhcp.md](coexistence-dhcp.md)).

## Coexistence with another DHCP server

If the **router** is the only DHCP server and cannot set PXE options, clients may never receive a boot filename. Options:

- **Dedicated VLAN** with only **simple-dhcpd**.
- **Router advanced DHCP** options (if available).
- **Professional** setups: relay + separate DHCP policies.

See [architecture.md](architecture.md).
