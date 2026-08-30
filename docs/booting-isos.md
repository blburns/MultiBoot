# Booting from ISOs over the network

You can offer **ISO images** from **simple-httpd** and boot them via **iPXE**. The right method depends on **firmware (BIOS vs UEFI)**, **ISO size**, and whether the ISO is **Linux-based**, **Windows**, or **hybrid**.

## Approaches (summary)

| Method | Firmware | ISO size | Notes |
|--------|----------|----------|--------|
| **memdisk + ISO in RAM** | Mostly **BIOS (PCBIOS)** | Must fit in RAM | Simple; fails or is unstable for large ISOs and many UEFI paths. |
| **Extract kernel + initrd** from ISO | BIOS & UEFI | Any (streamed) | Best for Linux installers; use distro’s netboot params + `iso-scan`/`findiso` if needed. |
| **wimboot** (WinPE from ISO contents) | BIOS & UEFI | N/A (WIM, not whole ISO) | Extract `boot.wim` / boot files from Windows/WinPE ISO. |
| **GRUB loopback** (netboot grub + config) | Often UEFI | Varies | Load `grub.efi` + config that `loopback`s HTTP ISO (advanced). |
| **iSCSI / SAN** | Varies | Full disk image | `sanboot` — separate setup; treats target as block device. |

For **datacenter menus**, prefer **kernel+initrd** or **wimboot** when possible; use **memdisk** only for **small** legacy tools on **BIOS**.

---

## 1. memdisk (whole ISO in memory)

Uses **Syslinux memdisk** to load the entire ISO as a virtual CD. The ISO is fetched over HTTP into RAM, so:

- Client needs **enough RAM** (ISO size + OS).
- **simple-httpd** should support **HTTP Range** (206) for reliability on large transfers (recommended).

**Place on HTTP server:**

- `memdisk` binary (from Syslinux, architecture-matched: `bios/memdisk` or bundled path).
- Your `.iso` file.

**Example iPXE (BIOS-oriented):**

```ipxe
#!ipxe
set base http://192.168.1.10/netboot/isos
kernel ${base}/memdisk iso
initrd ${base}/utils/small-tool.iso
boot
```

Parameters vary by ISO type (`iso`, `raw`, etc.). See [Syslinux memdisk](https://wiki.syslinux.org/wiki/index.php?title=Memdisk) and [iPXE memdisk](https://ipxe.org/cmd/kernel) notes.

**Limits:**

- **UEFI:** Many UEFI clients **do not** successfully boot arbitrary ISOs through memdisk; test per device.
- **Large ISOs** (multi‑GB installers): impractical; use extracted netboot or USB.

---

## 2. Linux installers: extract vmlinuz + initrd (recommended)

Most Linux ISOs contain **`/boot/vmlinuz`** and **`/boot/initrd.gz`** (or `.img`). Copy those to HTTP and pass the same **kernel cmdline** the ISO’s GRUB would use, often including:

- `iso-scan/filename=` or `findiso=` — if the installer must **see the full ISO** (still served over HTTP/NFS).
- Or **pure netinstall** — point to a mirror; no ISO needed on client.

Example pattern:

```ipxe
set base http://192.168.1.10/netboot/assets/debian-installer
kernel ${base}/linux vga=788 initrd=initrd.gz auto url=http://.../preseed.cfg
initrd ${base}/initrd.gz
boot
```

Exact parameters are **distro-specific** (Debian preseed, Ubuntu autoinstall, kickstart URL, etc.). This path works well on **UEFI and BIOS** when the kernel and initrd support the platform.

---

## 3. Windows / WinPE ISOs

Booting a **full Windows ISO** as one block via memdisk is generally **not** what you want.

- Extract **WinPE** / setup files and use **[wimboot](https://ipxe.org/wimboot)** (see [installable-systems.md](installable-systems.md) and [iPXE WinPE](https://ipxe.org/howto/winpe)).
- Or use **MDT/WDS** and chain from iPXE.

---

## 4. Serving ISOs from simple-httpd

- Store under e.g. `http-root/netboot/isos/<name>.iso`.
- Ensure **MIME** type is acceptable (often `application/octet-stream`).
- For **multi-GB** files, **Range requests** and **gigabit+** LAN avoid timeouts.
- **Disk space** and **legal** rights to redistribute images are your responsibility.

---

## 5. Menu integration

Add menu entries that either:

- `chain` a snippet per ISO (memdisk vs k+i), or  
- Use **`goto`** labels with `kernel`/`initrd` lines.

Example stub:

```ipxe
item memdisk_iso  Boot small ISO via memdisk (BIOS)
...
:memdisk_iso
chain ${netboot_root}/snippets/iso-example.ipxe
```

See [examples/http-root/netboot/snippets/iso-memdisk.ipxe.example](../examples/http-root/netboot/snippets/iso-memdisk.ipxe.example).

---

## References

- [iPXE scripting](https://ipxe.org/scripting) — `kernel`, `initrd`, `chain`, `imgfetch`
- [Syslinux memdisk](https://wiki.syslinux.org/wiki/index.php?title=Memdisk)
- [iPXE wimboot](https://ipxe.org/wimboot)
- [ipxe-menus.md](ipxe-menus.md)
