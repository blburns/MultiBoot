from pathlib import Path

from multi_netboot.profiles import render_site_unattended

GOLDENS = Path(__file__).resolve().parent / "goldens" / "lab-profiles"


def test_unattended_goldens(lab_site):
    files = render_site_unattended(lab_site, secrets={})
    for rel in (
        "unattended/debian-12-amd64/preseed.cfg",
        "unattended/ubuntu-24.04-amd64/user-data",
        "unattended/rocky-9-amd64/ks.cfg",
    ):
        expected = (GOLDENS / rel).read_text(encoding="utf-8")
        assert files[rel] == expected, rel
