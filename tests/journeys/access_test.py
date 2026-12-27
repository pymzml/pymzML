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
NATIVE_ID_ACCESS_FAILURES = {
    "gzip": "#486",
    "indexed_gzip": "#486",
    **BYTES_FAILURES,
}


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


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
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


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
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


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.contract
def test_random_access_during_iteration_does_not_disturb_it(synthetic):
    with pymzml.run.Reader(synthetic.source()) as reader:
        iterator = iter(reader)
        first = native_id(next(iterator))
        assert native_id(reader[NATIVE_IDS[4]]) == NATIVE_IDS[4]
        rest = [native_id(spectrum) for spectrum in iterator]

    assert [first, *rest] == NATIVE_IDS


def _write_single_line_mzml_with_tic(directory):
    """Write a single-line indexed mzML file with three spectra and a TIC."""
    padding = "x" * 2000
    parts = [
        '<indexedmzML><mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">',
        '<run id="r"><spectrumList count="3">',
    ]
    content = "".join(parts).encode("utf-8")
    index = []

    for scan in (1, 2, 3):
        item_id = f"scan={scan}"
        index.append((item_id, len(content)))
        content += (
            f'<spectrum index="{scan - 1}" id="{item_id}" defaultArrayLength="0">'
            '<cvParam accession="MS:1000511" name="ms level" value="1"/>'
            f'<userParam name="padding" value="{padding}"/>'
            "</spectrum>"
        ).encode("utf-8")

    content += b'</spectrumList><chromatogramList count="1">'
    tic_offset = len(content)
    content += (
        '<chromatogram index="0" id="TIC" defaultArrayLength="0">'
        f'<userParam name="padding" value="{padding}"/>'
        "</chromatogram>"
    ).encode("utf-8")
    content += b"</chromatogramList></run></mzML>"
    index_start = len(content)
    content += b'<indexList count="2"><index name="spectrum">'
    content += "".join(
        f'<offset idRef="{item_id}">{offset}</offset>' for item_id, offset in index
    ).encode("utf-8")
    content += (
        f'</index><index name="chromatogram">'
        f'<offset idRef="TIC">{tic_offset}</offset>'
        f"</index></indexList><indexListOffset>{index_start}</indexListOffset>"
        "</indexedmzML>"
    ).encode("utf-8")
    path = directory / "single_line_tic.mzML"
    path.write_bytes(content)
    return path


@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("scan_number", "expected_native_id"),
    [(1, NATIVE_IDS[0]), (3, NATIVE_IDS[2]), (5, NATIVE_IDS[4])],
)
def test_single_line_access_by_scan_number_returns_that_spectrum(
    tmp_path, scan_number, expected_native_id
):
    """A single-line mzML index stores every spectrum offset."""
    synthetic = write_mzml(tmp_path, container="plain", single_line=True)

    with pymzml.run.Reader(synthetic.source()) as reader:
        spectrum = reader[scan_number]

    assert isinstance(spectrum, pymzml.spec.Spectrum)
    assert native_id(spectrum) == expected_native_id


@pytest.mark.characterisation
@pytest.mark.parametrize("scan_number", [1, 2, 3])
def test_single_line_index_with_tic_returns_requested_spectrum(tmp_path, scan_number):
    """A trailing TIC offset on the same line does not shadow spectrum offsets."""
    path = _write_single_line_mzml_with_tic(tmp_path)

    with pymzml.run.Reader(path) as reader:
        spectrum = reader[scan_number]

    assert isinstance(spectrum, pymzml.spec.Spectrum)
    assert native_id(spectrum) == f"scan={scan_number}"
