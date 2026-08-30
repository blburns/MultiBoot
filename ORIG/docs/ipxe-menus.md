# iPXE menus and HTTP chaining

After the client loads **iPXE** from **TFTP**, control passes to iPXE scripts. MultiBoot uses **HTTP** for the main menu and payloads.

## Entry point

From TFTP, either:

1. **chain** to HTTP immediately:

   ```ipxe
   chain http://192.168.1.10/netboot/boot.ipxe
   ```

2. Or use an **embedded** script inside the iPXE binary (build-time) with the same `chain` line.

## boot.ipxe role

Typically **`boot.ipxe`** sets variables (optional) then loads the menu:

```ipxe
#!ipxe
set netboot_root http://192.168.1.10/netboot
chain ${netboot_root}/menu.ipxe
```

## Menu structure

iPXE supports **`menu`** / **`item`** / **`choose`**:

```ipxe
#!ipxe
menu Multiboot
item --gap -- ------------------------- utilities -------------------------
item shell    iPXE shell
item reboot   Reboot
choose --timeout 5000 --default shell target || goto cancel

:shell
shell
goto done

:reboot
reboot

:cancel
:done
```

See [examples/menu.ipxe](../examples/menu.ipxe) for a fuller pattern.

## Booting an OS over HTTP

Typical Linux netboot:

```ipxe
kernel ${netboot_root}/assets/debian/vmlinuz initrd=initrd.gz ...
initrd ${netboot_root}/assets/debian/initrd.gz
boot
```

Paths must exist on **simple-httpd**. Replace with your distro’s kernel, initrd, and kernel command line.

**Windows PE** (`wimboot` menu type):

```ipxe
kernel ${netboot_root}/assets/winpe/wimboot
initrd ${netboot_root}/assets/winpe/BCD BCD
initrd ${netboot_root}/assets/winpe/boot.sdi boot.sdi
initrd ${netboot_root}/assets/winpe/boot.wim boot.wim
boot
```

To boot **whole ISO** images (where appropriate), see [booting-isos.md](booting-isos.md).
Kernel command lines that contain `;` (Ubuntu autoinstall) are escaped by the renderer.

## Variables

| Variable | Meaning |
|----------|---------|
| `${netboot_root}` | Convention: base URL for your tree (set in script). |
| `${next-server}` | DHCP next-server (TFTP server); use if HTTP shares that IP. |
| `${filename}` | DHCP boot filename (often not needed after HTTP handoff). |

## include

Split menus:

```ipxe
#!ipxe
include http://192.168.1.10/netboot/snippets/debian.ipxe
```

## Limitations

- **HTTPS** requires iPXE built with appropriate crypto and trust store.
- **Secure Boot** may block custom **ipxe.efi** unless signed.

## References

- [iPXE scripting](https://ipxe.org/scripting)
- [integration-simple-httpd.md](integration-simple-httpd.md)
