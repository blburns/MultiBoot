from multi_netboot.catalog.load import catalog_by_vendor, load_catalogs
from multi_netboot.mirrors import load_mirror_catalog, resolve_for_release, resolve_mirror
from multi_netboot.profiles import load_profile_defs, render_profile, render_site_unattended


def test_mirror_ids_resolve_host_and_path():
    cat = load_mirror_catalog()
    debian = resolve_mirror(cat, "debian-official")
    assert debian.host == "deb.debian.org"
    assert debian.path == "/debian"
    rocky = resolve_mirror(cat, "rocky-official", version="9", arch="amd64")
    assert rocky.url.endswith("/rocky/9/BaseOS/x86_64/os")
    arm = resolve_mirror(cat, "rocky-official", version="9", arch="arm64")
    assert "/aarch64/" in arm.url
    cache = resolve_mirror(cat, "debian-site-cache")
    assert cache.type == "http_tree"


def test_site_mirror_map_binds_catalog(lab_site):
    catalogs = load_catalogs()
    debian = catalog_by_vendor(catalogs, "debian")
    resolved = resolve_for_release(lab_site, debian, "12", "amd64", "bookworm")
    assert resolved.id == "debian-official"


def test_profile_library_has_four_families():
    defs = load_profile_defs()
    families = {p.family for p in defs.values()}
    assert families >= {"debian-preseed", "ubuntu-autoinstall", "anaconda-ks", "late-bash"}


def test_debian_preseed_uses_mirror_host(lab_site):
    files = render_site_unattended(lab_site, secrets={})
    preseed = files["unattended/debian-12-amd64/preseed.cfg"]
    assert "d-i mirror/http/hostname string deb.debian.org" in preseed
    assert "d-i mirror/http/directory string /debian" in preseed
    assert "d-i netcfg/get_hostname string lab-debian" in preseed


def test_ubuntu_autoinstall_cloud_config(lab_site):
    files = render_site_unattended(lab_site, secrets={"user_name": "lab", "user_password_hash": "$6$x"})
    user = files["unattended/ubuntu-24.04-amd64/user-data"]
    meta = files["unattended/ubuntu-24.04-amd64/meta-data"]
    assert "autoinstall:" in user
    assert "hostname: lab-ubuntu" in user
    assert "username: lab" in user
    assert "instance-id: lab-ubuntu" in meta


def test_kickstart_url_matches_mirror(lab_site):
    files = render_site_unattended(lab_site, secrets={})
    ks = files["unattended/rocky-9-amd64/ks.cfg"]
    assert "url --url=https://download.rockylinux.org/pub/rocky/9/BaseOS/x86_64/os" in ks
    assert "network --bootproto=dhcp --hostname=lab-rocky" in ks


def test_secrets_never_required_for_render():
    defs = load_profile_defs()
    cat = load_mirror_catalog()
    mirror = resolve_mirror(cat, "debian-official")
    files = render_profile(defs["debian-preseed"], vars={"hostname": "x"}, mirror=mirror, secrets={})
    assert "preseed.cfg" in files


def test_dc1_topology_b_has_no_bindings(dc1_site):
    assert dc1_site.topology == "B"
    assert dc1_site.dhcp is None or not dc1_site.dhcp.enabled
    assert render_site_unattended(dc1_site) == {}
