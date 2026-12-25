"""Access journeys: reading spectra through ``Reader`` as users do.

Each journey runs against a synthetic file whose spectra are known (see
``tests/generator``). Every access checks that the spectrum returned has the
native ID that was asked for, so a wrong spectrum fails the test instead of
passing silently.

So far one file variant is covered: plain container, mzML index present,
Thermo native IDs with one controller, LF line endings (issue #443).
"""

import pytest

import pymzml
from generator.mzml import write_mzml


def native_id(spectrum):
    """The spectrum's full native ID: the ``id`` attribute of its element."""
    return spectrum.element.get("id")


@pytest.fixture
def synthetic(tmp_path):
    return write_mzml(tmp_path)


@pytest.mark.contract
def test_iteration_yields_every_spectrum_once_in_file_order(synthetic):
    with pymzml.run.Reader(synthetic.path) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == [
        "controllerType=0 controllerNumber=1 scan=1",
        "controllerType=0 controllerNumber=1 scan=2",
        "controllerType=0 controllerNumber=1 scan=3",
        "controllerType=0 controllerNumber=1 scan=4",
        "controllerType=0 controllerNumber=1 scan=5",
    ]


THERMO_NATIVE_IDS = [
    "controllerType=0 controllerNumber=1 scan=1",
    "controllerType=0 controllerNumber=1 scan=3",
    "controllerType=0 controllerNumber=1 scan=5",
]


@pytest.mark.contract
@pytest.mark.parametrize("requested", THERMO_NATIVE_IDS)
def test_access_by_native_id_returns_that_spectrum(synthetic, requested):
    with pymzml.run.Reader(synthetic.path) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested


@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("scan_number", "expected_native_id"),
    [
        (1, "controllerType=0 controllerNumber=1 scan=1"),
        (3, "controllerType=0 controllerNumber=1 scan=3"),
        (5, "controllerType=0 controllerNumber=1 scan=5"),
    ],
)
def test_integer_key_is_the_scan_number(synthetic, scan_number, expected_native_id):
    """An integer key is a scan number, not a position in the file."""
    with pymzml.run.Reader(synthetic.path) as reader:
        spectrum = reader[scan_number]

    assert native_id(spectrum) == expected_native_id


@pytest.mark.contract
def test_iteration_after_random_access_yields_every_spectrum(synthetic):
    requested = "controllerType=0 controllerNumber=1 scan=3"
    with pymzml.run.Reader(synthetic.path) as reader:
        assert native_id(reader[requested]) == requested
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == [
        "controllerType=0 controllerNumber=1 scan=1",
        "controllerType=0 controllerNumber=1 scan=2",
        "controllerType=0 controllerNumber=1 scan=3",
        "controllerType=0 controllerNumber=1 scan=4",
        "controllerType=0 controllerNumber=1 scan=5",
    ]


@pytest.mark.contract
def test_random_access_during_iteration_does_not_disturb_it(synthetic):
    requested = "controllerType=0 controllerNumber=1 scan=5"
    with pymzml.run.Reader(synthetic.path) as reader:
        iterator = iter(reader)
        first = native_id(next(iterator))
        assert native_id(reader[requested]) == requested
        rest = [native_id(spectrum) for spectrum in iterator]

    assert [first, *rest] == [
        "controllerType=0 controllerNumber=1 scan=1",
        "controllerType=0 controllerNumber=1 scan=2",
        "controllerType=0 controllerNumber=1 scan=3",
        "controllerType=0 controllerNumber=1 scan=4",
        "controllerType=0 controllerNumber=1 scan=5",
    ]
