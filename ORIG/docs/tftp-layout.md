# TFTP layout (simple-tftpd)

TFTP should stay **small and predictable**: primarily **iPXE** network boot programs (NBPs). Large kernels and initrds belong on **HTTP** ([integration-simple-httpd.md](integration-simple-httpd.md)).

## Suggested directory layout

```text
/var/tftp/   (or your simple-tftpd root_directory)
├── undionly.kpxe      # BIOS iPXE (common)
├── ipxe.efi           # UEFI x64 iPXE (example name)
└── boot.ipxe          # optional: tiny script that only chains to HTTP
```

File names must match whatever **simple-dhcpd** sends as **boot filename**.

## Obtaining iPXE binaries

- Build from [iPXE](https://ipxe.org/) with your embedded script if desired, or use prebuilt **undionly.kpxe** / **ipxe.efi** from trusted sources.
- **netboot.xyz** publishes NBPs that chain to their infrastructure; for **MultiBoot**, you typically want **generic iPXE** that chains to **your** `http://.../netboot/boot.ipxe`.

## Optional minimal boot.ipxe on TFTP

If the DHCP boot filename is **`boot.ipxe`** (text script), some stacks fetch it via TFTP. iPXE then executes it. Example content:

```ipxe
#!ipxe
chain http://192.168.1.10/netboot/boot.ipxe
```

Replace IP with your **simple-httpd** address. Alternatively, DHCP can point directly to **`undionly.kpxe`** with an **embedded** script in the binary that chains to HTTP — then TFTP may not need `boot.ipxe` at all.

## simple-tftpd configuration notes

- **root_directory** — Parent of the files above.
- **read_enabled** — true; **write_enabled** — false for production netboot.
- **allowed_extensions** — e.g. `kpxe`, `efi`, `pxe`, `ipxe`, `0` (some configs use numeric extensions).
- **allowed_clients** — Optionally restrict to your lab subnet.
- **max_file_size** — NBPs are small; a few MB ceiling is enough for TFTP root files.

See [examples/simple-tftpd-netboot.json](../examples/simple-tftpd-netboot.json).

## Troubleshooting

- **Timeout on TFTP** — Firewall **UDP 69**, correct **next-server** IP, filename spelling.
- **Wrong architecture** — UEFI client needs **.efi** NBP, not **.kpxe** only.
