import pytest

from multi_netboot.catalog.load import load_catalogs
from multi_netboot.site import load_site


@pytest.fixture
def lab_site():
    return load_site("lab")


@pytest.fixture
def dc1_site():
    return load_site("dc1")


@pytest.fixture
def catalogs():
    return load_catalogs()
