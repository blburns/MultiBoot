# Lab setup (macOS + Linux VM)

Control plane UI runs well on a Mac. DHCP/TFTP on privileged UDP 67/69 usually does **not**. Prefer a Linux VM or container on the netboot VLAN.

## Mac-only (tiny lab)

1. `./venv/bin/pip install -e ".[dev]"`
2. `./venv/bin/multi-netboot bundles fetch --dry-run` then copy `simple-*` into `bundles/darwin-arm64/` (or set `MULTI_NETBOOT_BUNDLE_ROOT`).
3. `./venv/bin/multi-netboot serve` → http://127.0.0.1:8743
4. Binding :67/:69 on macOS often needs root and still fights Internet Sharing. Use a VM if that fails.

## Linux VM (preferred for daemons)

1. Bridge the VM onto the PXE VLAN.
2. Fetch linux-amd64 or linux-arm64 bundles.
3. `multi-netboot render --site lab -o /var/lib/multi-netboot/lab`
4. Copy generated `http-root/netboot` into simple-httpd `document_root` and NBPs into TFTP root.
5. Stage kernel/initrd (see catalog `netboot.kernel` URLs) into `assets/...` (`multi-netboot assets-fetch --site lab` dry-runs the plan) and re-check `multi-netboot assets-status`.
6. Enlist NICs on the Machines page (or `sites/lab/machines.yaml`), then deploy.
7. Apply with `MULTI_NETBOOT_ALLOW_CONTROL=1` only when you intend to start daemons.

Linux may need `CAP_NET_BIND_SERVICE` or root for ports 67/69/80.

## iPXE NBPs

`multi-netboot bundles fetch` downloads `undionly.kpxe` and `ipxe.efi` into `data/ipxe/` (not committed). Place them on the TFTP root.
