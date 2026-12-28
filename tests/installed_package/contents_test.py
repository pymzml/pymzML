"""The installed wheel holds what users need, and nothing else.

The files are those the installed distribution lists in its RECORD; what they
should be comes from the checkout the wheel was built from. Run it with the
journeys, so that they are known to test the wheel (see CONTRIBUTING.rst,
"Installed-package check").
"""

from importlib.metadata import distribution
from pathlib import Path, PurePosixPath

import pytest

import pymzml

CHECKOUT = Path(__file__).parents[2]

OBO_FILES = "pymzml/obo/psi-ms-*.obo.gz"
TEST_CODE = (
    "**/tests/**",
    "**/test_*.py",
    "**/*_test.py",
    "**/conftest.py",
)

# Example data for pymzml/utils/read_moby_dick.py (docs: "Moby Dick as indexed Gzip").
EXAMPLE_DATA = {"pymzml/utils/Moby_Dick_indexed.gz"}


@pytest.fixture(scope="module")
def installed():
    """Paths the wheel installed, without its metadata and compiled bytecode."""
    dist = distribution("pymzml")
    metadata_dir = f"{dist.name}-{dist.version}.dist-info"
    return {
        path.as_posix()
        for path in dist.files
        if path.parts[0] != metadata_dir and "__pycache__" not in path.parts
    }


def in_checkout(pattern):
    paths = {p.relative_to(CHECKOUT).as_posix() for p in CHECKOUT.glob(pattern)}
    assert paths, f"no {pattern} in {CHECKOUT}"
    return paths


def is_expected(path):
    path = PurePosixPath(path)
    if any(path.full_match(pattern) for pattern in TEST_CODE):
        return False
    return (
        path.full_match("pymzml/**/*.py")
        or path.full_match(OBO_FILES)
        or path.as_posix() in EXAMPLE_DATA
    )


def test_tests_import_the_installed_package():
    installed_init = distribution("pymzml").locate_file("pymzml/__init__.py")
    assert Path(pymzml.__file__).resolve() == Path(installed_init).resolve()
    assert not Path(pymzml.__file__).resolve().is_relative_to(CHECKOUT / "pymzml")


def test_every_module_is_installed(installed):
    assert in_checkout("pymzml/**/*.py") - installed == set()


def test_every_obo_file_is_installed(installed):
    assert in_checkout(OBO_FILES) - installed == set()


def test_no_test_data_or_stray_files_are_installed(installed):
    assert {path for path in installed if not is_expected(path)} == set()
