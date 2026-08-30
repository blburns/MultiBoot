# iPXE NBPs

`multi-netboot bundles fetch` downloads `undionly.kpxe` and `ipxe.efi` here.
Firmware PXE loads these from TFTP; they then chain to HTTP `boot.ipxe`.

Do not commit the binaries (see `.gitignore`).
