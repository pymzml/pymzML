"""Access journeys: reading spectra through ``Reader`` as users do.

Each journey runs against a synthetic file whose spectra are known (see
``tests/generator``). Every access checks that the spectrum returned has the
native ID that was asked for, so a wrong spectrum fails the test instead of
passing silently.

The journeys run over every container (issue #444): plain, gzip, indexed
gzip (with a GSGR index) and in-memory bytes, the last also as a single-line
document (#370). Each container is read with the mzML index present, absent
and malformed (issue #445); see :func:`open_reader` for how each is opened.
All of that is repeated for every native ID format (issue #446). Every variant
has LF line endings.

Access by scan number runs only on the formats where that number is unique
(:data:`SCAN_NUMBERS`). What an integer key should mean for WIFF, Bruker TDF,
Waters and Thermo with two controllers is not decided yet, so nothing is
recorded for them here.

A journey that fails on some variants because of a known bug lists them with
``@pytest.mark.known_failures({variant: "#issue"})``; the ``synthetic``
fixture marks the test ``xfail(strict=True)`` on those variants, so a fix
turns the run red until the entry is removed. Keyword arguments restrict an
entry to some parameter values, e.g. ``position=(2, 4)``; a test can carry
several such markers.

pymzML has no accessor for the full native ID (``Spectrum.ID`` is only the
scan number), so :func:`native_id` reads the ``id`` attribute of the
spectrum's ``element``, the XML element a ``Spectrum`` is constructed from.
"""

from typing import NamedTuple

import pytest

import pymzml
from generator.mzml import MZML_INDEX_STATES, NATIVE_ID_FORMATS, write_mzml

# The native IDs of the generated file in file order, by native ID format,
# written out instead of taken from the generator so that the tests don't share
# its assumptions.
NATIVE_IDS = {
    "thermo": [
        "controllerType=0 controllerNumber=1 scan=1",
        "controllerType=0 controllerNumber=1 scan=2",
        "controllerType=0 controllerNumber=1 scan=3",
        "controllerType=0 controllerNumber=1 scan=4",
        "controllerType=0 controllerNumber=1 scan=5",
    ],
    "thermo_two_controllers": [
        "controllerType=0 controllerNumber=1 scan=1",
        "controllerType=0 controllerNumber=1 scan=2",
        "controllerType=0 controllerNumber=1 scan=3",
        "controllerType=4 controllerNumber=1 scan=1",
        "controllerType=4 controllerNumber=1 scan=2",
    ],
    "wiff": [
        "sample=1 period=1 cycle=1 experiment=1",
        "sample=1 period=1 cycle=1 experiment=2",
        "sample=1 period=1 cycle=2 experiment=1",
        "sample=1 period=1 cycle=2 experiment=2",
        "sample=1 period=1 cycle=3 experiment=1",
    ],
    "bruker_tdf": [
        "frame=1 scan=1",
        "frame=1 scan=2",
        "frame=2 scan=1",
        "frame=2 scan=2",
        "frame=3 scan=1",
    ],
    "waters": [
        "function=1 process=0 scan=1",
        "function=2 process=0 scan=1",
        "function=1 process=0 scan=2",
        "function=2 process=0 scan=2",
        "function=1 process=0 scan=3",
    ],
    "scan_number_only": ["scan=1", "scan=2", "scan=3", "scan=4", "scan=5"],
    "peak_list": ["index=0", "index=1", "index=2", "index=3", "index=4"],
    "custom": [
        "CustomID=1 suffix",
        "CustomID=2 suffix",
        "CustomID=3 suffix",
        "CustomID=4 suffix",
        "CustomID=5 suffix",
    ],
}

assert set(NATIVE_IDS) == set(NATIVE_ID_FORMATS), "a native ID format has no journeys"

# The scan numbers (the number at the end of the native ID) in file order, for
# the formats where each one names a single spectrum.
SCAN_NUMBERS = {
    "thermo": [1, 2, 3, 4, 5],
    "scan_number_only": [1, 2, 3, 4, 5],
    "peak_list": [0, 1, 2, 3, 4],
}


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


class Variant(NamedTuple):
    container: str
    single_line: bool
    mzml_index: str
    native_id_format: str


# Variant id -> variant. A file with an mzML index and Thermo native IDs from
# one controller keeps the container's id; the others add a suffix for each
# difference, e.g. "gzip-index_absent-wiff".
VARIANTS = {
    container_id
    + ("" if mzml_index == "present" else f"-index_{mzml_index}")
    + ("" if native_id_format == "thermo" else f"-{native_id_format}"): Variant(
        container, single_line, mzml_index, native_id_format
    )
    for native_id_format in NATIVE_IDS
    for mzml_index in MZML_INDEX_STATES
    for container_id, (container, single_line) in CONTAINER_VARIANTS.items()
}
SCAN_NUMBER_VARIANTS = [
    variant_id
    for variant_id, variant in VARIANTS.items()
    if variant.native_id_format in SCAN_NUMBERS
]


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


# Known bugs, by variant.


def _bytes_issue(variant):
    """Why every journey fails on in-memory bytes.

    Without an mzML index, bytes opened with build_index_from_scratch=True
    fail on the first read (#491). Single-line bytes fail as soon as the reader
    opens them (#370), before any of the other bugs is reached.
    """
    if variant.mzml_index == "absent":
        return "#491"
    return "#370" if variant.single_line else "#487"


BYTES_FAILURES = {
    variant_id: _bytes_issue(variant)
    for variant_id, variant in VARIANTS.items()
    if variant.container == "bytes"
}
# The gzip containers don't read the mzML index, so every index state fails
# the same way.
NATIVE_ID_ACCESS_FAILURES = {
    **{
        variant_id: "#486"
        for variant_id, variant in VARIANTS.items()
        if variant.container in ("gzip", "indexed_gzip")
    },
    **BYTES_FAILURES,
}
# Native IDs without "scan=" are looked up in the mzML index, others are searched
# for in the file. So with a malformed index only these return the wrong spectrum
# (#492), except for the first one, whose offset is right.
MALFORMED_INDEX_NATIVE_ID_FAILURES = {
    variant_id: "#492"
    for variant_id, variant in VARIANTS.items()
    if variant.container == "plain"
    and variant.mzml_index == "malformed"
    and variant.native_id_format in ("wiff", "peak_list", "custom")
}


def _scan_number_issue(variant):
    """Why access by scan number fails on a plain file, or None.

    Without an mzML index, the built offset table isn't used for integer keys
    (#357). For ``index=`` native IDs the mzML index isn't used for them either,
    valid or not (#500). Otherwise the offset in a malformed index is trusted and
    the wrong spectrum returned (#492). The first spectrum is always found, so
    only later scan numbers fail.
    """
    if variant.mzml_index == "absent":
        return "#357"
    if variant.native_id_format == "peak_list":
        return "#500"
    return "#492" if variant.mzml_index == "malformed" else None


SCAN_NUMBER_FAILURES = {
    variant_id: issue
    for variant_id, variant in VARIANTS.items()
    if variant.container == "plain"
    and variant.native_id_format in SCAN_NUMBERS
    and (issue := _scan_number_issue(variant)) is not None
}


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


def _write_variant(request, tmp_path):
    issue = _known_failure(request.node, request.param)
    if issue is not None:
        request.applymarker(pytest.mark.xfail(strict=True, reason=issue))
    return write_mzml(tmp_path, **VARIANTS[request.param]._asdict())


@pytest.fixture(params=list(VARIANTS))
def synthetic(request, tmp_path):
    """The generated file, in every variant."""
    return _write_variant(request, tmp_path)


@pytest.fixture(params=SCAN_NUMBER_VARIANTS)
def synthetic_with_scan_numbers(request, tmp_path):
    """The generated file, in the variants whose scan numbers are unique."""
    return _write_variant(request, tmp_path)


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.contract
def test_iteration_yields_every_spectrum_once_in_file_order(synthetic):
    with open_reader(synthetic) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS[synthetic.native_id_format]


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.known_failures(MALFORMED_INDEX_NATIVE_ID_FAILURES, position=(2, 4))
@pytest.mark.contract
@pytest.mark.parametrize("position", [0, 2, 4])
def test_access_by_native_id_returns_that_spectrum(synthetic, position):
    requested = NATIVE_IDS[synthetic.native_id_format][position]

    with open_reader(synthetic) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.known_failures(SCAN_NUMBER_FAILURES, position=(2, 4))
@pytest.mark.characterisation
@pytest.mark.parametrize("position", [0, 2, 4])
def test_integer_key_is_the_scan_number(synthetic_with_scan_numbers, position):
    """An integer key is the number at the end of the native ID.

    It is not a position in the file: Thermo scan number 1 is at position 0.
    """
    synthetic = synthetic_with_scan_numbers
    scan_number = SCAN_NUMBERS[synthetic.native_id_format][position]

    with open_reader(synthetic) as reader:
        spectrum = reader[scan_number]

    assert native_id(spectrum) == NATIVE_IDS[synthetic.native_id_format][position]


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.known_failures(MALFORMED_INDEX_NATIVE_ID_FAILURES)
@pytest.mark.contract
def test_iteration_after_access_by_native_id_yields_every_spectrum(synthetic):
    expected = NATIVE_IDS[synthetic.native_id_format]

    with open_reader(synthetic) as reader:
        assert native_id(reader[expected[2]]) == expected[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == expected


@pytest.mark.known_failures({**BYTES_FAILURES, **SCAN_NUMBER_FAILURES})
@pytest.mark.characterisation
def test_iteration_after_access_by_scan_number_yields_every_spectrum(
    synthetic_with_scan_numbers,
):
    """Characterisation because the access step relies on integer = scan number.

    An integer key is looked up in the mzML index, a native ID string with a
    scan number is not, so this takes a different path than the native-ID
    journey above.
    """
    synthetic = synthetic_with_scan_numbers
    expected = NATIVE_IDS[synthetic.native_id_format]
    scan_number = SCAN_NUMBERS[synthetic.native_id_format][2]

    with open_reader(synthetic) as reader:
        assert native_id(reader[scan_number]) == expected[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == expected


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.known_failures(MALFORMED_INDEX_NATIVE_ID_FAILURES)
@pytest.mark.contract
def test_random_access_during_iteration_does_not_disturb_it(synthetic):
    expected = NATIVE_IDS[synthetic.native_id_format]

    with open_reader(synthetic) as reader:
        iterator = iter(reader)
        first = native_id(next(iterator))
        assert native_id(reader[expected[4]]) == expected[4]
        rest = [native_id(spectrum) for spectrum in iterator]

    assert [first, *rest] == expected
