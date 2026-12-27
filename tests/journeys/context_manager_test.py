"""Context manager journeys: ``with Reader(...)`` releases the file (#448).

Whether a file is open is read from the operating system, not from pymzML:
:func:`open_handles` looks for the file among the process's file descriptors.
"""

import os

import pytest

from generator.expected_native_ids import NATIVE_IDS
from journeys.variants import (
    BYTES_OPENING_FAILURES,
    GSGR_INDEX_FAILURES,
    THERMO_VARIANTS,
    VARIANTS,
    native_id,
    open_reader,
    write_variant,
)

SPECTRUM_IDS = NATIVE_IDS["thermo"]
FILE_VARIANTS = [v for v in THERMO_VARIANTS if VARIANTS[v].container != "bytes"]
BYTES_VARIANTS = [v for v in THERMO_VARIANTS if VARIANTS[v].container == "bytes"]

# More descriptors than a test run opens; new ones get the lowest free number.
MAX_DESCRIPTORS = 1024


def open_handles(path):
    """How many of this process's file descriptors have ``path`` open."""
    file_stat = os.stat(path)
    handles = 0
    for descriptor in range(MAX_DESCRIPTORS):
        try:
            handles += os.path.samestat(os.fstat(descriptor), file_stat)
        except OSError:  # not an open descriptor
            continue
    return handles


@pytest.fixture(params=FILE_VARIANTS)
def synthetic(request, tmp_path):
    """The generated file with chromatograms, in every variant on disk."""
    return write_variant(request, tmp_path, chromatograms=True)


@pytest.fixture(params=BYTES_VARIANTS)
def synthetic_bytes(request, tmp_path):
    """The generated file as in-memory bytes, in every variant."""
    return write_variant(request, tmp_path, chromatograms=True)


def read_nothing(reader):
    pass


def iterate_to_the_end(reader):
    assert [native_id(spectrum) for spectrum in reader] == SPECTRUM_IDS


def stop_iterating_early(reader):
    assert native_id(next(iter(reader))) == SPECTRUM_IDS[0]


def access_a_spectrum(reader):
    assert native_id(reader[1]) == SPECTRUM_IDS[0]


def access_the_tic(reader):
    assert native_id(reader["TIC"]) == "TIC"


@pytest.mark.known_failures(
    GSGR_INDEX_FAILURES, use=(access_a_spectrum, access_the_tic)
)
@pytest.mark.contract
@pytest.mark.parametrize(
    "use",
    [
        read_nothing,
        iterate_to_the_end,
        stop_iterating_early,
        access_a_spectrum,
        access_the_tic,
    ],
)
def test_leaving_the_block_releases_the_file(synthetic, use):
    with open_reader(synthetic) as reader:
        use(reader)
        assert open_handles(synthetic.path) > 0

    assert open_handles(synthetic.path) == 0


@pytest.mark.contract
def test_an_error_in_the_block_releases_the_file_and_is_raised(synthetic):
    with pytest.raises(LookupError, match="raised in the block"):
        with open_reader(synthetic) as reader:
            assert native_id(next(iter(reader))) == SPECTRUM_IDS[0]
            raise LookupError("raised in the block")

    assert open_handles(synthetic.path) == 0


@pytest.mark.contract
def test_close_releases_the_file_without_a_with_block(synthetic):
    reader = open_reader(synthetic)
    assert open_handles(synthetic.path) > 0

    reader.close()

    assert open_handles(synthetic.path) == 0


@pytest.mark.known_failures(BYTES_OPENING_FAILURES)
@pytest.mark.characterisation
def test_leaving_the_block_closes_the_stream_passed_in(synthetic_bytes):
    """In-memory bytes have no file handle; the caller's stream is closed."""
    stream = synthetic_bytes.source()

    with open_reader(synthetic_bytes, source=stream):
        assert not stream.closed

    assert stream.closed
