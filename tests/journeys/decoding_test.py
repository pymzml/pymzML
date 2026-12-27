"""Decoding journey: spectrum arrays read back as they were written (#450).

The arrays below are the input of the generator, which writes them as 32-bit or
64-bit floats, uncompressed or zlib-compressed. Decoding doesn't depend on the
file variant, so the journey runs on one plain file per encoding.

Arrays are compared after ``tolist()``, which gives Python floats. Comparing NumPy
floats instead would hide lost precision: NumPy rounds a Python float to 32 bits
before it compares it with a 32-bit one.
"""

import pytest

import pymzml
from generator.expected_native_ids import NATIVE_IDS
from generator.mzml import COMPRESSIONS, write_mzml
from journeys.variants import native_id

# The m/z and intensity arrays of each spectrum, by float precision. Lengths
# differ, and no intensity array is sorted unless it holds a single value.
PEAKS = {
    # Values a 32-bit float holds exactly: sums of a few powers of two, up to
    # the largest 24-bit integer.
    32: [
        ([100.5, 445.125, 1999.9375], [7.0, 16777215.0, 0.0009765625]),
        ([350.25], [12.5]),
        ([150.75, 151.75, 152.75, 153.75], [4.0, 1.0, 3.0, 2.0]),
        ([200.0625, 200.125], [1048576.5, 0.0]),
        ([300.5, 301.5, 302.5, 303.5, 304.5], [5.5, 4.5, 6.5, 0.5, 9.5]),
    ],
    # Values that need 64 bits: a 32-bit float would change them.
    64: [
        ([100.1, 445.12002468, 1999.987654321], [7.3, 16777217.0, 1e-300]),
        ([350.123456789], [12.7]),
        ([150.1, 151.2, 152.3, 153.4], [4.4, 1.1, 3.3, 2.2]),
        ([200.00000001, 200.00000002], [1e300, 0.1]),
        ([300.1, 301.1, 302.1, 303.1, 304.1], [5.6, 4.6, 6.6, 0.6, 9.6]),
    ],
}


@pytest.fixture(params=COMPRESSIONS)
def compression(request):
    return request.param


@pytest.fixture(params=PEAKS, ids=["32bit", "64bit"])
def precision(request):
    return request.param


@pytest.fixture
def reader(tmp_path, precision, compression):
    synthetic = write_mzml(
        tmp_path,
        precision=precision,
        compression=compression,
        peaks=PEAKS[precision],
    )
    with pymzml.run.Reader(synthetic.source()) as reader:
        yield reader


@pytest.mark.contract
def test_mz_and_intensity_arrays_are_the_arrays_written(reader, precision):
    read = [(native_id(s), s.mz.tolist(), s.i.tolist()) for s in reader]

    assert read == [
        (expected_id, mz, intensity)
        for expected_id, (mz, intensity) in zip(
            NATIVE_IDS["thermo"], PEAKS[precision], strict=True
        )
    ]


@pytest.mark.contract
def test_raw_peaks_pair_the_arrays_written(reader, precision):
    """``peaks("raw")`` decodes the arrays itself, not through ``mz`` and ``i``."""
    read = [(native_id(s), s.peaks("raw").tolist()) for s in reader]

    assert read == [
        (expected_id, [list(peak) for peak in zip(mz, intensity, strict=True)])
        for expected_id, (mz, intensity) in zip(
            NATIVE_IDS["thermo"], PEAKS[precision], strict=True
        )
    ]
