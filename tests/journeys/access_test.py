"""Access journeys: reading spectra through ``Reader`` as users do.

Each journey runs against a synthetic file whose spectra are known (see
``tests/generator``). Every access checks that the spectrum returned has the
native ID that was asked for, so a wrong spectrum fails the test instead of
passing silently.

The journeys run over every container (issue #444): plain, gzip, indexed
gzip (with a GSGR index) and in-memory bytes, the last also as a single-line
document (#370). Each container is read with the mzML index present, absent
and malformed (issue #445); see ``open_reader`` in ``variants.py`` for how each
is opened. Indexed gzip files are also read with a malformed GSGR index (issue
#449). All of that is repeated for every native ID format (issue #446), and with LF
and CRLF line endings (issue #447), except that a single-line document has none.

Access by scan number runs only on the formats where that number is unique
(:data:`SCAN_NUMBERS`). What an integer key should mean for WIFF, Bruker TDF,
Waters and Thermo with two controllers is not decided yet, so nothing is
recorded for them here.

Journeys that fail because of a known bug are listed with ``known_failures``; see
``variants.py``.
"""

import io
import re
from unittest.mock import patch

import pytest

from generator.expected_native_ids import NATIVE_IDS
from generator.mzml import NATIVE_ID_FORMATS
from journeys.variants import (
    BYTES_FAILURES,
    GSGR_INDEX_FAILURES,
    VARIANTS,
    native_id,
    open_reader,
    write_variant,
)

assert set(NATIVE_IDS) == set(NATIVE_ID_FORMATS), "a native ID format has no journeys"

# The scan numbers (the number at the end of the native ID) in file order, for
# the formats where each one names a single spectrum.
SCAN_NUMBERS = {
    "thermo": [1, 2, 3, 4, 5],
    "scan_number_only": [1, 2, 3, 4, 5],
    "peak_list": [0, 1, 2, 3, 4],
}
SCAN_NUMBER_VARIANTS = [
    variant_id
    for variant_id, variant in VARIANTS.items()
    if variant.native_id_format in SCAN_NUMBERS
]


# Known bugs, by variant.

# The gzip containers don't read the mzML index, so every index state fails
# the same way. The GSGR index has no native IDs, so it makes no difference
# whether it is malformed. Once #486 is fixed, the malformed ones may need #505.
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
    and "scan=" not in NATIVE_IDS[variant.native_id_format][0]
}


def _scan_number_issue(variant):
    """Why access by scan number fails on a plain file, or None.

    Without an mzML index, the built offset table isn't used for integer keys
    (#357). For ``index=`` native IDs the mzML index isn't used for them either,
    valid or not, and the search that replaces it fails in files as small as
    these (#500). Otherwise the offset in a malformed index is trusted and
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


@pytest.fixture(params=list(VARIANTS))
def synthetic(request, tmp_path):
    """The generated file, in every variant."""
    return write_variant(request, tmp_path)


@pytest.fixture(params=SCAN_NUMBER_VARIANTS)
def synthetic_with_scan_numbers(request, tmp_path):
    """The generated file, in the variants whose scan numbers are unique."""
    return write_variant(request, tmp_path)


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


@pytest.mark.known_failures({**BYTES_FAILURES, **GSGR_INDEX_FAILURES})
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


@pytest.mark.characterisation
@pytest.mark.parametrize("padding", [0, 6])
def test_scan_lookup_uses_valid_index_without_rescanning(tmp_path, padding):
    synthetic = write_mzml(tmp_path)
    content = re.sub(
        rb">(\d+)</offset>",
        lambda m: f">{int(m[1]) - padding}</offset>".encode(),
        synthetic.content,
    )
    synthetic.path.write_bytes(content)

    class IndexedFile(io.BytesIO):
        def read(self, size=-1):
            assert self.tell() != 0, "lookup rescanned the file from the start"
            return super().read(size)

    with pymzml.run.Reader(synthetic.source()) as reader:
        with patch("builtins.open", return_value=IndexedFile(content)):
            assert native_id(reader[3]) == NATIVE_IDS[2]


@pytest.mark.characterisation
@pytest.mark.parametrize("target", [b"<spectrum ", b"<spectrumList", b"<indexList "])
def test_scan_lookup_with_repeated_index_offsets(tmp_path, target):
    synthetic = write_mzml(tmp_path)
    offset = synthetic.content.index(target)
    # Every entry points to the first spectrum (#492) or outside the spectra.
    synthetic.path.write_bytes(
        re.sub(rb">\d+</offset>", f">{offset}</offset>".encode(), synthetic.content)
    )

    with pymzml.run.Reader(synthetic.source()) as reader:
        assert native_id(reader[3]) == NATIVE_IDS[2]


@pytest.mark.known_failures(NATIVE_ID_ACCESS_FAILURES)
@pytest.mark.known_failures(MALFORMED_INDEX_NATIVE_ID_FAILURES)
@pytest.mark.contract
def test_iteration_after_access_by_native_id_yields_every_spectrum(synthetic):
    expected = NATIVE_IDS[synthetic.native_id_format]

    with open_reader(synthetic) as reader:
        assert native_id(reader[expected[2]]) == expected[2]
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == expected


@pytest.mark.known_failures(
    {**BYTES_FAILURES, **GSGR_INDEX_FAILURES, **SCAN_NUMBER_FAILURES}
)
@pytest.mark.characterisation
def test_iteration_after_access_by_scan_number_yields_every_spectrum(
    synthetic_with_scan_numbers,
):
    """Characterisation because the access step relies on integer = scan number.

    With ``scan=`` native IDs an integer key is looked up in the mzML index and
    a native ID string is searched for in the file; with ``index=`` it is the
    other way round. Either way this takes a different path than the native-ID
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
