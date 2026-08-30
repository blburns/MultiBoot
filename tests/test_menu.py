from pathlib import Path

from multi_netboot.menu.compile import compile_menus

GOLDENS = Path(__file__).resolve().parent / "goldens" / "lab-menu"


def test_nested_menu_files(lab_site):
    compiled = compile_menus(lab_site)
    assert "boot.ipxe" in compiled.files
    assert "menu.ipxe" in compiled.files
    assert "menus/debian.ipxe" in compiled.files
    assert "menus/debian-12.ipxe" in compiled.files
    assert "menus/debian-12-amd64.ipxe" in compiled.files
    assert "menus/ubuntu-24.04-amd64.ipxe" in compiled.files
    assert "menus/rocky-9-amd64.ipxe" in compiled.files
    assert "menus/tools.ipxe" in compiled.files


def test_root_menu_has_system_actions(lab_site):
    text = compile_menus(lab_site).files["menu.ipxe"]
    assert text.startswith("#!ipxe\n")
    assert "item debian      Debian" in text
    assert "item ubuntu      Ubuntu" in text
    assert "item local      Boot local disk" in text
    assert "item shell      iPXE shell" in text
    assert "item reboot     Reboot" in text
    assert "chain ${netboot_root}/menus/debian.ipxe" in text


def test_debian_amd64_preseed_and_native_paths(lab_site):
    text = compile_menus(lab_site).files["menus/debian-12-amd64.ipxe"]
    assert "assets/debian/12/amd64/linux" in text
    assert "preseed/url=http://192.168.50.10/netboot/unattended/debian-12-amd64/preseed.cfg" in text
    assert "auto=true" in text
    assert "item rescue      Rescue" in text


def test_ubuntu_autoinstall_escapes_semicolon(lab_site):
    text = compile_menus(lab_site).files["menus/ubuntu-24.04-amd64.ipxe"]
    assert r"ds=nocloud-net\;s=http://192.168.50.10/netboot/unattended/ubuntu-24.04-amd64/" in text
    assert "autoinstall" in text


def test_rocky_kickstart_and_inst_repo(lab_site):
    text = compile_menus(lab_site).files["menus/rocky-9-amd64.ipxe"]
    assert "inst.ks=http://192.168.50.10/netboot/unattended/rocky-9-amd64/ks.cfg" in text
    assert "inst.repo=https://download.rockylinux.org/pub/rocky/9/BaseOS/x86_64/os" in text


def test_menu_snapshots(lab_site):
    compiled = compile_menus(lab_site)
    keys = [
        "menu.ipxe",
        "menus/debian.ipxe",
        "menus/debian-12-amd64.ipxe",
        "menus/ubuntu-24.04-amd64.ipxe",
        "menus/rocky-9-amd64.ipxe",
    ]
    for rel in keys:
        expected = (GOLDENS / rel).read_text(encoding="utf-8")
        assert compiled.files[rel] == expected, rel
