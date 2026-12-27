"""Spectrum count journey: what ``Reader.get_spectrum_count()`` reports.

The file declares a spectrum count in its header (``<spectrumList count>``).
The generator writes a deliberately inconsistent file that declares 7 spectra
but holds 5, so the test can tell which of the two numbers pymzML reports.
"""

import pytest

import pymzml
from generator.mzml import write_mzml

DECLARED_COUNT = 7
SPECTRA_IN_FILE = 5


@pytest.mark.characterisation
def test_spectrum_count_is_the_count_declared_in_the_header(tmp_path):
    """The count comes from the header, not from the spectra in the file."""
    synthetic = write_mzml(tmp_path, spectrum_list_count=DECLARED_COUNT)

    with pymzml.run.Reader(synthetic.source()) as reader:
        count = reader.get_spectrum_count()
        spectra = sum(1 for _ in reader)

    assert spectra == SPECTRA_IN_FILE
    assert count == DECLARED_COUNT
