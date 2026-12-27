"""Chromatogram journeys: reading chromatograms, including the TIC (#448).

The generated file holds five spectra, then a TIC and an SRM chromatogram. The
journeys run over every container, mzML index and GSGR index state and line
ending (see ``variants.py``), with Thermo native IDs only: the native ID format is about
spectra. Every access checks that the item returned has the ID that was asked for.
"""

import pytest

from generator.expected_chromatograms import CHROMATOGRAMS
from generator.expected_native_ids import NATIVE_IDS
from journeys.variants import (
    BYTES_FAILURES,
    BYTES_OPENING_FAILURES,
    GSGR_INDEX_FAILURES,
    THERMO_VARIANTS,
    VARIANTS,
    native_id,
    open_reader,
    write_variant,
)

SPECTRUM_IDS = NATIVE_IDS["thermo"]
CHROMATOGRAM_IDS = list(CHROMATOGRAMS)
TIC, SRM = CHROMATOGRAM_IDS

# Known bugs, by variant.

# In a plain file, every chromatogram but the TIC is looked up in the mzML index,
# so a malformed one returns a spectrum instead (#492). The TIC is searched for in
# the file; that also works on bytes, as long as they can be opened. In indexed gzip
# files both are looked up in the GSGR index.
SRM_FAILURES = {
    **BYTES_FAILURES,
    **GSGR_INDEX_FAILURES,
    **{
        variant_id: "#492"
        for variant_id in THERMO_VARIANTS
        if VARIANTS[variant_id].container == "plain"
        and VARIANTS[variant_id].mzml_index == "malformed"
    },
}
# With spectra in the file, the reader doesn't see the chromatogram list (#502).
CHROMATOGRAM_COUNT_FAILURES = {
    **{variant_id: "#502" for variant_id in THERMO_VARIANTS},
    **BYTES_OPENING_FAILURES,
}


@pytest.fixture(params=THERMO_VARIANTS)
def synthetic(request, tmp_path):
    """The generated file with chromatograms, in every variant with Thermo native IDs."""
    return write_variant(request, tmp_path, chromatograms=True)


@pytest.mark.known_failures(
    {**BYTES_OPENING_FAILURES, **GSGR_INDEX_FAILURES}, chromatogram_id=(TIC,)
)
@pytest.mark.known_failures(SRM_FAILURES, chromatogram_id=(SRM,))
@pytest.mark.contract
@pytest.mark.parametrize("chromatogram_id", CHROMATOGRAM_IDS)
def test_access_by_id_returns_that_chromatogram(synthetic, chromatogram_id):
    expected = CHROMATOGRAMS[chromatogram_id]

    with open_reader(synthetic) as reader:
        chromatogram = reader[chromatogram_id]

    assert native_id(chromatogram) == chromatogram_id
    assert list(chromatogram.time) == expected.time
    assert list(chromatogram.i) == expected.intensity


@pytest.mark.known_failures(CHROMATOGRAM_COUNT_FAILURES)
@pytest.mark.contract
@pytest.mark.parametrize("position", [0, 1])
def test_get_chromatogram_by_position_returns_that_chromatogram(synthetic, position):
    """Positions count chromatograms only, from 0."""
    with open_reader(synthetic) as reader:
        chromatogram = reader.get_chromatogram(position)

    assert native_id(chromatogram) == CHROMATOGRAM_IDS[position]


@pytest.mark.known_failures(CHROMATOGRAM_COUNT_FAILURES)
@pytest.mark.contract
def test_chromatogram_count_is_the_number_of_chromatograms(synthetic):
    with open_reader(synthetic) as reader:
        assert reader.get_chromatogram_count() == 2


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.contract
def test_iteration_yields_chromatograms_after_the_spectra_when_asked(synthetic):
    with open_reader(synthetic, skip_chromatogram=False) as reader:
        ids = [native_id(item) for item in reader]

    assert ids == SPECTRUM_IDS + CHROMATOGRAM_IDS


@pytest.mark.known_failures(BYTES_FAILURES)
@pytest.mark.characterisation
def test_iteration_skips_chromatograms_by_default(synthetic):
    with open_reader(synthetic) as reader:
        ids = [native_id(item) for item in reader]

    assert ids == SPECTRUM_IDS


@pytest.mark.known_failures(
    {**BYTES_FAILURES, **GSGR_INDEX_FAILURES}, chromatogram_id=(TIC,)
)
@pytest.mark.known_failures(SRM_FAILURES, chromatogram_id=(SRM,))
@pytest.mark.contract
@pytest.mark.parametrize("chromatogram_id", CHROMATOGRAM_IDS)
def test_chromatogram_access_during_iteration_does_not_disturb_it(
    synthetic, chromatogram_id
):
    with open_reader(synthetic) as reader:
        iterator = iter(reader)
        first = native_id(next(iterator))
        assert native_id(reader[chromatogram_id]) == chromatogram_id
        rest = [native_id(spectrum) for spectrum in iterator]

    assert [first, *rest] == SPECTRUM_IDS
