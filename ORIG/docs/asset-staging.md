# Asset staging

MultiBoot renders **scripts and daemon configs**. You populate **kernels, initrds, WIMs, and ISOs**. Do not commit installer binaries to this repository.

Default HTTP layout (simple-httpd document root):

```text
<document_root>/netboot/
├── boot.ipxe                 # rendered
├── menu.ipxe                 # rendered
├── snippets/                 # optional hand-written fragments
├── assets/
│   ├── debian/vmlinuz initrd.gz
│   ├── ubuntu/vmlinuz initrd
│   ├── rocky/vmlinuz initrd.img
│   ├── clonezilla/vmlinuz initrd.img
│   ├── systemrescue/vmlinuz initrd.img
│   └── winpe/wimboot BCD boot.sdi boot.wim
├── isos/memdisk
│   └── tools/*.iso
└── unattended/
    ├── preseed/debian.cfg
    ├── autoinstall/user-data  meta-data
    ├── kickstart/rocky.ks
    └── windows/unattend.xml
```

Mirror under [examples/http-root/netboot/](../examples/http-root/netboot/).

## Linux kernel + initrd (recommended)

1. Download the distro **netinst** or **dvd** ISO (you need redistribution rights).
2. Mount or extract; copy the installer kernel and initrd:

| Distro | Typical ISO paths | HTTP destination |
|--------|-------------------|------------------|
| Debian | `install.amd/vmlinuz`, `install.amd/initrd.gz` | `assets/debian/` |
| Ubuntu Server | `casper/vmlinuz`, `casper/initrd` | `assets/ubuntu/` |
| Rocky / Alma / RHEL | `images/pxeboot/vmlinuz`, `images/pxeboot/initrd.img` | `assets/rocky/` |
| Clonezilla | `live/vmlinuz`, `live/initrd.img` | `assets/clonezilla/` |
| SystemRescue | `sysresccd/boot/x86_64/vmlinuz` + matching initramfs | `assets/systemrescue/` |

3. Point `menu` `linux` entries at those paths. Add unattended URLs on `cmdline` (`preseed/url=`, `autoinstall`, `inst.ks=`).
4. Record checksums (SHA256 of the ISO and of the extracted files) in a local `SHA256SUMS` next to the assets.

Unattended stubs: [examples/http-root/netboot/unattended/](../examples/http-root/netboot/unattended/). Edit identity, disk, and mirror URLs before production use.

## Ubuntu autoinstall

nocloud-net needs a directory with `user-data` and `meta-data` (empty `meta-data` is valid). The kernel cmdline must include `ds=nocloud-net;s=http://.../unattended/autoinstall/` (trailing slash). MultiBoot escapes `;` in generated iPXE so it is not treated as a script separator.

## Windows PE (wimboot)

See [iPXE WinPE](https://ipxe.org/howto/winpe) and [iPXE wimboot](https://ipxe.org/wimboot).

1. Install the **Windows ADK** + WinPE add-on on a licensed Windows machine.
2. `copype amd64 C:\WinPE` (or use a custom `boot.wim` from your deployment pipeline).
3. Download **wimboot** from the iPXE project (not from random mirrors).
4. Stage on HTTP:

```text
assets/winpe/wimboot
assets/winpe/BCD          # from WinPE media boot/BCD
assets/winpe/boot.sdi
assets/winpe/boot.wim     # sources/boot.wim
```

Optional: `bootmgr` / `bootmgr.efi` if your WinPE set requires them (`bootmgr` / `bootmgr_efi` on the `wimboot` menu entry).

5. Keep `unattend.xml` **inside** the WIM or serve [unattended/windows/unattend.xml](../examples/http-root/netboot/unattended/windows/unattend.xml) only if your WinPE is built to fetch it. Do not expose secrets on an open HTTP tree.

BIOS **and** UEFI both work with wimboot when the WIM matches the firmware (use an amd64 WinPE for typical UEFI x64 and 64-bit BIOS).

## memdisk ISOs (BIOS, small only)

Copy Syslinux `memdisk` to `isos/memdisk` and a **small** ISO to `isos/tools/`. Large desktop/Windows ISOs will not fit in RAM and often fail on UEFI. Prefer extract K+I or wimboot.

## Checksums and integrity

```bash
# After staging
( cd /srv/http/netboot && find assets isos unattended -type f ! -name SHA256SUMS -print0 \
    | sort -z | xargs -0 sha256sum > SHA256SUMS )
```

Re-verify after copies. Optional HTTPS for iPXE requires a custom iPXE build with your CA.

## HTTP Range

Large kernels and WIMs benefit from **206 Partial Content**. After deploy:

```bash
python3 scripts/verify-http-range.py http://192.168.50.10/netboot/assets/debian/vmlinuz
```

See [integration-simple-httpd.md](integration-simple-httpd.md).
