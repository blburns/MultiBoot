from multi_netboot.catalog.load import catalog_by_vendor, load_catalogs


def test_catalogs_load_three_installer_families():
    catalogs = load_catalogs()
    vendors = {c.vendor: c for c in catalogs}
    assert "debian" in vendors
    assert "ubuntu" in vendors
    assert "rocky" in vendors
    assert vendors["debian"].family == "debian-installer"
    assert vendors["ubuntu"].family == "subiquity"
    assert vendors["rocky"].family == "anaconda"
    assert "bookworm" in {r.id for r in vendors["debian"].releases}
    assert "trixie" in {r.id for r in vendors["debian"].releases}
    assert "stretch" in {r.id for r in vendors["debian"].releases}
    debian_ids = [r.id for r in vendors["debian"].releases]
    assert debian_ids == ["trixie", "bookworm", "bullseye", "buster", "stretch"]
    ubuntu_versions = {r.version for r in vendors["ubuntu"].releases}
    assert {"18.04", "20.04", "22.04", "24.04", "26.04"} <= ubuntu_versions
    assert any(r.version == "24.04" for r in vendors["ubuntu"].releases)
    rocky_ids = {r.id for r in vendors["rocky"].releases}
    assert rocky_ids == {"8", "9", "10"}
    assert {r.id for r in vendors["alma"].releases} == {"8", "9", "10"}
    assert {r.id for r in vendors["centos-stream"].releases} == {"8", "9", "10"}
    assert {r.id for r in vendors["rhel"].releases} == {"7", "8", "9", "10"}


def test_centos_linux_not_in_catalog():
    vendors = {c.vendor for c in load_catalogs()}
    assert "centos" not in vendors
    assert "centos-stream" in vendors


def test_tools_is_separate_vendor():
    tools = catalog_by_vendor(load_catalogs(), "tools")
    assert tools.family == "tools"
    assert tools.releases[0].id == "clonezilla"


def test_duplicate_vendor_rejected(tmp_path, monkeypatch):
    (tmp_path / "a.yaml").write_text(
        "vendor: debian\nlabel: D\nfamily: debian-installer\nmirror_key: debian\nreleases: []\n",
        encoding="utf-8",
    )
    (tmp_path / "b.yaml").write_text(
        "vendor: debian\nlabel: D2\nfamily: debian-installer\nmirror_key: debian\nreleases: []\n",
        encoding="utf-8",
    )
    import pytest

    with pytest.raises(ValueError, match="duplicate"):
        load_catalogs(tmp_path)
