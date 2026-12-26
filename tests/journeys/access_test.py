"""Access journeys: reading spectra through ``Reader`` as users do.

Each journey runs against a synthetic file whose spectra are known (see
``tests/generator``). Every access checks that the spectrum returned has the
native ID that was asked for, so a wrong spectrum fails the test instead of
passing silently.

The journeys run over every container (issue #444): plain, gzip, indexed
gzip (with a GSGR index) and in-memory bytes, the last also as a single-line
document (#370). Each container is read with the mzML index present, absent
and malformed (issue #445); see :func:`open_reader` for how each is opened.
Every variant has Thermo native IDs with one controller and LF line endings.

A journey that fails on some variants because of a known bug lists them with
``@pytest.mark.known_failures({variant: "#issue"})``; the ``synthetic``
fixture marks the test ``xfail(strict=True)`` on those variants, so a fix
turns the run red until the entry is removed. Keyword arguments restrict an
entry to some parameter values, e.g. ``scan_number=(3, 5)``; a test can carry
several such markers.

pymzML has no accessor for the full native ID (``Spectrum.ID`` is only the
scan number), so :func:`native_id` reads the ``id`` attribute of the
spectrum's ``element``, the XML element a ``Spectrum`` is constructed from.
"""

import pytest

import pymzml
from generator.mzml import MZML_INDEX_STATES, write_mzml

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


# Container variant id -> (container, single_line).
CONTAINER_VARIANTS = {
    "plain": ("plain", False),
    "gzip": ("gzip", False),
    "indexed_gzip": ("indexed_gzip", False),
    "bytes": ("bytes", False),
    "bytes_single_line": ("bytes", True),
}

# Variant id -> (container, single_line, mzml_index). A file with an mzML
# index keeps the container's id; the other index states add a suffix.
VARIANTS = {
    container_id
    + ("" if mzml_index == "present" else f"-index_{mzml_index}"): (
        container,
        single_line,
        mzml_index,
    )
    for mzml_index in MZML_INDEX_STATES
    for container_id, (container, single_line) in CONTAINER_VARIANTS.items()
}


def open_reader(synthetic):
    """Open ``synthetic`` as a user would.

    Without an mzML index the user asks for a built offset table
    (``build_index_from_scratch=True``). A malformed index looks like any
    other, so that file is opened with the default arguments.
    """
    return pymzml.run.Reader(
        synthetic.source(),
        build_index_from_scratch=synthetic.mzml_index == "absent",
    )


# Known bugs, by variant. Single-line bytes fail as soon as the reader opens
# them (#370), before any of the other bugs is reached. Without an mzML index,
# bytes opened with build_index_from_scratch=True fail even earlier (#491).
BYTES_FAILURES = {
    "bytes": "#487",
    "bytes_single_line": "#370",
    "bytes-index_malformed": "#487",
    "bytes_single_line-index_malformed": "#370",
    "bytes-index_absent": "#491",
    "bytes_single_line-index_absent": "#491",
}
# The gzip containers don't read the mzML index, so every index state fails
# the same way.
NATIVE_ID_ACCESS_FAILURES = {
    **{
        variant: "#486"
        for variant, (container, _, _) in VARIANTS.items()
        if container in ("gzip", "indexed_gzip")
    },
    **BYTES_FAILURES,
}
# Scan number access on plain files without a usable mzML index: without one,
# the built offset table isn't used for integer keys (#357); with a malformed
# one, the stored offset is trusted and the wrong spectrum returned (#492).
# Both find the first spectrum, so only later scan numbers fail.
SCAN_NUMBER_FAILURES = {"plain-index_absent": "#357", "plain-index_malformed": "#492"}


def _known_failure(node, variant):
    """The issue a ``known_failures`` marker names for this test, or None."""
    params = getattr(node, "callspec", None)
    params = params.params if params else {}
    for marker in node.iter_markers("known_failures"):
        (by_variant,) = marker.args
        assert set(by_variant) <= set(VARIANTS), f"unknown variant in {by_variant}"
        assert set(marker.kwargs) <= set(params), f"unknown parameter in {marker}"
        if variant in by_variant and all(
            params[name] in values for name, values in marker.kwargs.items()
        ):
            return by_variant[variant]
    return None


@pytest.fixture(params=list(VARIANTS))
def synthetic(request, tmp_path):
    issue = _known_failure(request.node, request.param)
    if issue is not None:
        request.applymarker(pytest.mark.xfail(strict=True, reason=issue))
    container, single_line, mzml_index = VARIANTS[request.param]
    return write_mzml(
        tmp_path, container=container, single_line=single_line, mzml_index=mzml_index
    )


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.contract
def test_iteration_yields_every_spectrum_once_in_file_order(synthetic):
    with open_reader(synthetic) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.contract
@pytest.mark.parametrize("requested", [NATIVE_IDS[0], NATIVE_IDS[2], NATIVE_IDS[4]])
def test_access_by_native_id_returns_that_spectrum(synthetic, requested):
    with open_reader(synthetic) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.known_failures(SCAN_NUMBER_FAILURES, scan_number=(3, 5))
@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("scan_number", "expected_native_id"),
    [(1, NATIVE_IDS[0]), (3, NATIVE_IDS[2]), (5, NATIVE_IDS[4])],
)
def test_integer_key_is_the_scan_number(synthetic, scan_number, expected_native_id):
    """An integer key is a scan number, not a position in the file."""
    with open_reader(synthetic) as reader:
        spectrum = reader[scan_number]

    assert native_id(spectrum) == expected_native_id


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.contract
def test_iteration_after_access_by_native_id_yields_every_spectrum(synthetic):
    with open_reader(synthetic) as reader:
        assert native_id(reader[NATIVE_IDS[2]]) == NATIVE_IDS[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.known_failures({**BYTES_FAILURES, **SCAN_NUMBER_FAILURES})
@pytest.mark.characterisation
def test_iteration_after_access_by_scan_number_yields_every_spectrum(synthetic):
    """Characterisation because the access step relies on integer = scan number.

    An integer key is looked up in the mzML index, a native ID string is not,
    so this takes a different path than the native-ID journey above.
    """
    with open_reader(synthetic) as reader:
        assert native_id(reader[3]) == NATIVE_IDS[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.contract
def test_random_access_during_iteration_does_not_disturb_it(synthetic):
    with open_reader(synthetic) as reader:
        iterator = iter(reader)
        first = native_id(next(iterator))
        assert native_id(reader[NATIVE_IDS[4]]) == NATIVE_IDS[4]
        rest = [native_id(spectrum) for spectrum in iterator]

    assert [first, *rest] == NATIVE_IDS
