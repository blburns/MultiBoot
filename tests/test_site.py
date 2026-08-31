from multi_netboot.assets import expected_assets
from multi_netboot.site import load_site, list_sites


def test_lab_and_dc1_present():
    assert set(list_sites()) >= {"lab", "dc1"}
    lab = load_site("lab")
    assert lab.topology == "A"
    assert lab.dhcp and lab.dhcp.enabled
    dc1 = load_site("dc1")
    assert dc1.topology == "B"


def test_asset_expectations_include_debian_kernel(lab_site):
    rows = expected_assets(lab_site)
    debian = next(
        r for r in rows if r.vendor == "debian" and r.release == "bookworm" and r.arch == "amd64"
    )
    assert debian.staged_kernel == "assets/debian/12/amd64/linux"
    assert "debian-installer/amd64/linux" in debian.source_kernel
    assert debian.ready is False
