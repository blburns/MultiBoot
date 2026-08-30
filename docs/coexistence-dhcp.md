# Coexistence with existing DHCP (Topology B)

When a **router or corporate DHCP server** already issues leases, do **not** run **simple-dhcpd** on the same broadcast domain unless you intend proxy/helper DHCP.

Reuse the same TFTP (iPXE NBPs) and HTTP (menus, installers) as Topology A. Only the **PXE boot parameters** (next-server / option 66, bootfile / option 67) move to the existing DHCP path.

## Config

Use [configs/topology-b.yaml](../configs/topology-b.yaml): **omit `dhcp:`** so `multiboot render` skips `dist/dhcp/`.

```bash
multiboot validate -c configs/topology-b.yaml
multiboot render -c configs/topology-b.yaml -o ./dist
# Deploy dist/http/ and dist/tftp* only
```

## Option 1 — Dedicated install VLAN (preferred)

Move install clients to Topology A ([architecture.md](architecture.md), [lab-checklist.md](lab-checklist.md)). No coexistence required.

## Option 2 — Router / existing DHCP options

If the existing server can set PXE options:

| Setting | Typical mapping | Example |
|---------|-----------------|---------|
| TFTP / next-server | SIADDR or **option 66** | `192.168.50.10` |
| Boot filename | **option 67** | `undionly.kpxe` (BIOS) or `ipxe.efi` (UEFI) |

Many home routers expose a single bootfile only. Then:

- Use one NBP (usually BIOS **or** UEFI-only lab), or
- Use **proxy DHCP** (below) for per-architecture files.

### Common router UIs

- **“TFTP server” / “next server”** → TFTP host IP.
- **“Boot file” / “filename”** → `undionly.kpxe` or `ipxe.efi` as seen in the TFTP root.
- **ISC dhcpd** (authoritative, not proxy):

```text
subnet 192.168.50.0 netmask 255.255.255.0 {
  range 192.168.50.100 192.168.50.200;
  option routers 192.168.50.1;
  next-server 192.168.50.10;
  if option arch = 00:07 {
    filename "ipxe.efi";
  } else {
    filename "undionly.kpxe";
  }
}
```

(`option arch` may need `option dhcp-parameter-request-list` / `option architecture-type` depending on dhcpd version.)

## Option 3 — Proxy DHCP (leases stay on the router)

A **proxy** answers PXE clients with options 66/67 but **does not allocate IPs**. Example: **dnsmasq** in proxy mode — [examples/dnsmasq-proxy-dhcp.conf](../examples/dnsmasq-proxy-dhcp.conf).

```text
Client DISCOVER ──► router DHCP          ──► ACK (lease only)
Client DISCOVER ──► proxy (dnsmasq)      ──► PXE offer (next-server + bootfile)
Client TFTP     ──► simple-tftpd
Client HTTP     ──► simple-httpd
```

Rules:

- Proxy must see the same broadcasts (same L2, or DHCP relay + PXE helper).
- Do **not** enable dnsmasq’s DHCP pool on that interface (that would compete for leases).
- Keep **simple-tftpd** as the TFTP server; disable dnsmasq TFTP unless you intend to replace simple-tftpd.

## Option 4 — Embedded iPXE (no PXE filename)

If the existing DHCP **cannot** set a bootfile:

- Boot iPXE from USB or a NIC ROM with an **embedded** script: `chain http://192.168.50.10/netboot/boot.ipxe`
- Or chain from another already-working PXE environment.

TFTP is then optional.

## Checklist

- [ ] Existing DHCP still the only **lease** server.
- [ ] Option 66/67 **or** proxy **or** embedded iPXE is in place.
- [ ] `curl` of `http://<http>/netboot/boot.ipxe` returns 200 from a client VLAN address.
- [ ] BIOS and UEFI each get the matching NBP (or you accept a single-arch lab).
- [ ] simple-dhcpd is **not** started on this segment (Topology B).

See [dhcp-pxe.md](dhcp-pxe.md) and [production-checklist.md](production-checklist.md).
