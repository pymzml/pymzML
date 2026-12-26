"""Access journeys: reading spectra through ``Reader`` as users do.

Each journey runs against a synthetic file whose spectra are known (see
``tests/generator``). Every access checks that the spectrum returned has the
native ID that was asked for, so a wrong spectrum fails the test instead of
passing silently.

So far two container variants are covered: plain file on disk and in-memory
``io.BytesIO`` bytes, with Thermo native IDs from one controller and LF line
endings (issues #443, #487).

pymzML has no accessor for the full native ID (``Spectrum.ID`` is only the
scan number), so :func:`native_id` reads the ``id`` attribute of the
spectrum's ``element``, the XML element a ``Spectrum`` is constructed from.
"""

import io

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


def _strip_mzml_index(indexed_bytes):
    """Return an unindexed mzML document from an indexed synthetic file."""
    text = indexed_bytes.decode("utf-8")
    mzml_start = text.index("<mzML ")
    mzml_end = text.index("</mzML>") + len("</mzML>")
    mzml_body = text[mzml_start:mzml_end].replace(
        "<mzML ", '<mzML xmlns="http://psi.hupo.org/ms/mzml" ', 1
    )
    return ('<?xml version="1.0" encoding="utf-8"?>\n' + mzml_body + "\n").encode(
        "utf-8"
    )


@pytest.fixture
def synthetic(tmp_path):
    return write_mzml(tmp_path)


@pytest.fixture(params=["path", "bytes"])
def mzml_source(synthetic, request):
    if request.param == "path":
        return synthetic.path
    return io.BytesIO(synthetic.path.read_bytes())


@pytest.mark.contract
def test_iteration_yields_every_spectrum_once_in_file_order(mzml_source):
    with pymzml.run.Reader(mzml_source) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.contract
@pytest.mark.parametrize("requested", [NATIVE_IDS[0], NATIVE_IDS[2], NATIVE_IDS[4]])
def test_access_by_native_id_returns_that_spectrum(mzml_source, requested):
    with pymzml.run.Reader(mzml_source) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested


@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("scan_number", "expected_native_id"),
    [(1, NATIVE_IDS[0]), (3, NATIVE_IDS[2]), (5, NATIVE_IDS[4])],
)
def test_integer_key_is_the_scan_number(mzml_source, scan_number, expected_native_id):
    """An integer key is a scan number, not a position in the file."""
    with pymzml.run.Reader(mzml_source) as reader:
        spectrum = reader[scan_number]

    assert native_id(spectrum) == expected_native_id


@pytest.mark.contract
def test_iteration_after_access_by_native_id_yields_every_spectrum(mzml_source):
    with pymzml.run.Reader(mzml_source) as reader:
        assert native_id(reader[NATIVE_IDS[2]]) == NATIVE_IDS[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.characterisation
def test_iteration_after_access_by_scan_number_yields_every_spectrum(mzml_source):
    """Characterisation because the access step relies on integer = scan number.

    An integer key is looked up in the mzML index, a native ID string is not,
    so this takes a different path than the native-ID journey above.
    """
    with pymzml.run.Reader(mzml_source) as reader:
        assert native_id(reader[3]) == NATIVE_IDS[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS


@pytest.mark.contract
def test_random_access_during_iteration_does_not_disturb_it(mzml_source):
    with pymzml.run.Reader(mzml_source) as reader:
        iterator = iter(reader)
        first = native_id(next(iterator))
        assert native_id(reader[NATIVE_IDS[4]]) == NATIVE_IDS[4]
        rest = [native_id(spectrum) for spectrum in iterator]

    assert [first, *rest] == NATIVE_IDS


@pytest.mark.contract
def test_reiteration_yields_every_spectrum_again(mzml_source):
    with pymzml.run.Reader(mzml_source) as reader:
        first_pass = [native_id(spectrum) for spectrum in reader]
        second_pass = [native_id(spectrum) for spectrum in reader]

    assert first_pass == NATIVE_IDS
    assert second_pass == NATIVE_IDS


@pytest.mark.contract
def test_bytes_stream_remains_open_after_closing_reader(synthetic):
    stream = io.BytesIO(synthetic.path.read_bytes())
    with pymzml.run.Reader(stream) as reader:
        assert native_id(reader[NATIVE_IDS[2]]) == NATIVE_IDS[2]
        assert [native_id(spectrum) for spectrum in reader] == NATIVE_IDS

    assert not stream.closed


@pytest.mark.contract
@pytest.mark.parametrize("requested", [NATIVE_IDS[0], NATIVE_IDS[2], NATIVE_IDS[4]])
def test_unindexed_bytes_access_by_native_id(synthetic, requested):
    stream = io.BytesIO(_strip_mzml_index(synthetic.path.read_bytes()))
    with pymzml.run.Reader(stream) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested


@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("scan_number", "expected_native_id"),
    [(1, NATIVE_IDS[0]), (3, NATIVE_IDS[2]), (5, NATIVE_IDS[4])],
)
def test_unindexed_bytes_access_by_scan_number(
    synthetic, scan_number, expected_native_id
):
    stream = io.BytesIO(_strip_mzml_index(synthetic.path.read_bytes()))
    with pymzml.run.Reader(stream) as reader:
        spectrum = reader[scan_number]

    assert native_id(spectrum) == expected_native_id
