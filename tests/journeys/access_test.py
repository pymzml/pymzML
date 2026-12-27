"""Access journeys: reading spectra through ``Reader`` as users do.

Each journey runs against a synthetic file whose spectra are known (see
``tests/generator``). Every access checks that the spectrum returned has the
native ID that was asked for, so a wrong spectrum fails the test instead of
passing silently.

The journeys run over every container (issue #444): plain, gzip, indexed
gzip (with a GSGR index) and in-memory bytes, the last also as a single-line
document (#370). Every variant has an mzML index, Thermo native IDs with one
controller and LF line endings.

A journey that fails on some variants because of a known bug lists them with
``@pytest.mark.known_failures({variant: "#issue"})``; the ``synthetic``
fixture marks the test ``xfail(strict=True)`` on those variants, so a fix
turns the run red until the entry is removed.

pymzML has no accessor for the full native ID (``Spectrum.ID`` is only the
scan number), so :func:`native_id` reads the ``id`` attribute of the
spectrum's ``element``, the XML element a ``Spectrum`` is constructed from.
"""

import pytest

import pymzml
from generator.mzml import write_mzml

# The native IDs of the generated file in file order, written out instead of
# taken from the generator so that the tests don't share its assumptions.
NATIVE_IDS = [
    "controllerType=0 controllerNumber=1 scan=1",
    "controllerType=0 controllerNumber=1 scan=2",
    "controllerType=0 controllerNumber=1 scan=3",
    "controllerType=0 controllerNumber=1 scan=4",
    "controllerType=0 controllerNumber=1 scan=5",
]


def native_id(spectrum):
    """The spectrum's full native ID: the ``id`` attribute of its element."""
    return spectrum.element.get("id")


# Variant id -> (container, single_line).
VARIANTS = {
    "plain": ("plain", False),
    "gzip": ("gzip", False),
    "indexed_gzip": ("indexed_gzip", False),
    "bytes": ("bytes", False),
    "bytes_single_line": ("bytes", True),
}


# Known bugs, by variant. Single-line bytes fail as soon as the reader opens
# them (#370), before any of the other bugs is reached.
BYTES_FAILURES = {"bytes": "#487", "bytes_single_line": "#370"}


@pytest.fixture(params=list(VARIANTS))
def synthetic(request, tmp_path):
    known_failures = request.node.get_closest_marker("known_failures")
    if known_failures is not None:
        (by_variant,) = known_failures.args
        assert set(by_variant) <= set(VARIANTS), f"unknown variant in {by_variant}"
        if request.param in by_variant:
            request.applymarker(
                pytest.mark.xfail(strict=True, reason=by_variant[request.param])
            )
    container, single_line = VARIANTS[request.param]
    return write_mzml(tmp_path, container=container, single_line=single_line)


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.contract
def test_iteration_yields_every_spectrum_once_in_file_order(synthetic):
    with pymzml.run.Reader(synthetic.source()) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.contract
@pytest.mark.parametrize("requested", [NATIVE_IDS[0], NATIVE_IDS[2], NATIVE_IDS[4]])
def test_access_by_native_id_returns_that_spectrum(synthetic, requested):
    with pymzml.run.Reader(synthetic.source()) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("scan_number", "expected_native_id"),
    [(1, NATIVE_IDS[0]), (3, NATIVE_IDS[2]), (5, NATIVE_IDS[4])],
)
def test_integer_key_is_the_scan_number(synthetic, scan_number, expected_native_id):
    """An integer key is a scan number, not a position in the file."""
    with pymzml.run.Reader(synthetic.source()) as reader:
        spectrum = reader[scan_number]

    assert native_id(spectrum) == expected_native_id


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.contract
def test_iteration_after_access_by_native_id_yields_every_spectrum(synthetic):
    with pymzml.run.Reader(synthetic.source()) as reader:
        assert native_id(reader[NATIVE_IDS[2]]) == NATIVE_IDS[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.characterisation
def test_iteration_after_access_by_scan_number_yields_every_spectrum(synthetic):
    """Characterisation because the access step relies on integer = scan number.

    An integer key is looked up in the mzML index, a native ID string is not,
    so this takes a different path than the native-ID journey above.
    """
    with pymzml.run.Reader(synthetic.source()) as reader:
        assert native_id(reader[3]) == NATIVE_IDS[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.contract
def test_random_access_during_iteration_does_not_disturb_it(synthetic):
    with pymzml.run.Reader(synthetic.source()) as reader:
        iterator = iter(reader)
        first = native_id(next(iterator))
        assert native_id(reader[NATIVE_IDS[4]]) == NATIVE_IDS[4]
        rest = [native_id(spectrum) for spectrum in iterator]

    assert [first, *rest] == NATIVE_IDS


@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("container", "expected_error"),
    [("gzip", StopIteration), ("indexed_gzip", KeyError)],
)
@pytest.mark.parametrize(
    "requested",
    [
        "controllerType=0 controllerNumber=2 scan=2",
        "controllerType=0 controllerNumber=1 scan=99",
        "nonexistent",
    ],
)
def test_missing_or_mismatched_native_id_raises_for_gzip(
    tmp_path, container, expected_error, requested
):
    """A native ID that shares only a scan number or is absent must not match."""
    file = write_mzml(tmp_path, container=container)
    with pymzml.run.Reader(file.source()) as reader:
        with pytest.raises(expected_error):
            reader[requested]
        assert [native_id(spectrum) for spectrum in reader] == NATIVE_IDS
