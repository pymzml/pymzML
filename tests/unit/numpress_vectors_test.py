"""MS-Numpress codecs against the vectors of the reference implementation.

Source: https://github.com/ms-numpress/ms-numpress at commit
61acddbce26db586d1cf4e873f2acf225c9d8526 (Apache-2.0). The inputs are those of
its own tests (``src/main/cpp/MSNumpressTest.cpp`` and
``src/main/python/test_pymsnumpress.py``). Those tests spell out all bytes only
for LINEAR_INTEGERS, and otherwise check lengths and single bytes, so the bytes
here were printed by the C++ reference encoder itself: see
``scripts/numpress_reference_vectors.cpp``.

Encoding is compared byte for byte. Decoding is compared with the original
values, within the rounding error the codec's definition allows. The codecs have
no zlib step of their own: pymzML inflates the data before decoding, so the
zlib variants are checked by reading a spectrum.
"""

import base64
import zlib

import numpy as np
import pytest

from pymzml.run import Reader

pynumpress = pytest.importorskip("pynumpress")

INTEGERS = [100.0, 101.0, 102.0, 103.0]
FOUR = [100.0, 200.0, 300.00005, 400.0001]
# Falls back to almost zero, so the linear prediction is far off.
DROP = [100.0, 200.0, 300.00005, 0.0001]
SEVEN = [100.0, 200.0, 300.00005, 400.0001, 450.0001, 455.0001, 700.0001]
NEAR_ZERO = [0.0, 0.0001, 0.0002, 999999.0]

LINEAR_SINGLE = "40f86a000000000080969800"
LINEAR_INTEGERS = "40f86a000000000080969800201d9a0088"
PIC_INTEGERS = "646656666676"
SLOF_FOUR = "40c388000000000047b429cfefde24ea"

# values, fixed point, encoded bytes
LINEAR = [
    pytest.param(INTEGERS, 1e5, LINEAR_INTEGERS, id="integers"),
    # The optimal fixed point stores values close to the 32-bit integer limit.
    pytest.param(
        INTEGERS,
        21262214.0,
        "417446f8600000005890bb7edeffff7f88",
        id="integers, optimal fp",
    ),
    pytest.param(FOUR, 1e5, "40f86a000000000080969800002d31017580", id="four"),
    pytest.param(DROP, 1e5, "40f86a000000000080969800002d3101759006ad9d", id="drop"),
    pytest.param(
        SEVEN, 5.0, "4014000000000000f4010000e803000088e60ef150b4", id="seven, fp 5"
    ),
    pytest.param(
        SEVEN,
        500.0,
        "407f40000000000050c30000a086010088c85e9cc18a30c4d1",
        id="seven, fp 500",
    ),
    pytest.param(
        SEVEN,
        5e4,
        "40e86a0000000000404b4c008096980073ffae5ad9da0faadd200b17b0",
        id="seven, fp 5e4",
    ),
    pytest.param(
        SEVEN,
        5e5,
        "411e84800000000080f0fa0200e1f505691897a7828e906da8ae100e0727",
        id="seven, fp 5e5",
    ),
    pytest.param(
        SEVEN,
        5e6,
        "415312d0000000000065cd1d00ca9a3b6af8968c491190c5c692000c868740",
        id="seven, fp 5e6",
    ),
]


# values, encoded bytes
PIC = [
    pytest.param(INTEGERS, PIC_INTEGERS, id="integers"),
    pytest.param(NEAR_ZERO, "8883f324f0", id="near zero"),
]

# values, fixed point, encoded bytes
SLOF = [
    pytest.param(FOUR, 10000.0, SLOF_FOUR, id="four"),
    pytest.param(NEAR_ZERO, 4743.0, "40b2870000000000000000000100f7ff", id="near zero"),
]

# Dividing by the fixed point (and exp() for slof) adds a few units in the last
# place on top of the codec's own rounding.
FLOAT_ERROR = 4 * np.finfo(np.float64).eps

def as_uint8(encoded_hex):
    return np.frombuffer(bytes.fromhex(encoded_hex), dtype=np.uint8)


def assert_decoded_linear(result, values, fixed_point):
    """Linear stores round(value * fixed_point): at most half a step off."""
    np.testing.assert_allclose(result, values, rtol=FLOAT_ERROR, atol=0.5 / fixed_point)


def assert_decoded_pic(result, values):
    """Pic stores the value rounded to an integer: at most 0.5 off."""
    np.testing.assert_allclose(result, values, rtol=0, atol=0.5)


def assert_decoded_slof(result, values, fixed_point):
    """Slof stores round(log(value + 1) * fixed_point): half a step off in log
    space is a factor of exp(0.5 / fixed_point) on value + 1."""
    np.testing.assert_allclose(
        np.asarray(result) + 1,
        np.asarray(values) + 1,
        rtol=np.expm1(0.5 / fixed_point) + FLOAT_ERROR,
        atol=0,
    )


@pytest.mark.parametrize("values, fixed_point, encoded", LINEAR)
def test_encode_linear(values, fixed_point, encoded):
    result = pynumpress.encode_linear(np.array(values), fixed_point)
    assert bytes(result).hex() == encoded


@pytest.mark.parametrize("values, fixed_point, encoded", LINEAR)
def test_decode_linear(values, fixed_point, encoded):
    result = pynumpress.decode_linear(as_uint8(encoded))
    assert_decoded_linear(result, values, fixed_point)


def test_decode_linear_single_value():
    result = pynumpress.decode_linear(as_uint8(LINEAR_SINGLE))
    assert_decoded_linear(result, [100.0], 1e5)


def test_encode_linear_single_value():
    result = pynumpress.encode_linear(np.array([100.0]), 1e5)
    assert bytes(result).hex() == LINEAR_SINGLE


@pytest.mark.parametrize("values, encoded", PIC)
def test_encode_pic(values, encoded):
    result = pynumpress.encode_pic(np.array(values))
    assert bytes(result).hex() == encoded


@pytest.mark.parametrize("values, encoded", PIC)
def test_decode_pic(values, encoded):
    assert_decoded_pic(pynumpress.decode_pic(as_uint8(encoded)), values)


@pytest.mark.parametrize("values, fixed_point, encoded", SLOF)
def test_encode_slof(values, fixed_point, encoded):
    result = pynumpress.encode_slof(np.array(values), fixed_point)
    assert bytes(result).hex() == encoded


@pytest.mark.parametrize("values, fixed_point, encoded", SLOF)
def test_decode_slof(values, fixed_point, encoded):
    result = pynumpress.decode_slof(as_uint8(encoded))
    assert_decoded_slof(result, values, fixed_point)


# Expected values as asserted in test_pymsnumpress.py.
def test_optimal_linear_fixed_point():
    assert pynumpress.optimal_linear_fixed_point(np.array(INTEGERS)) == 21262214.0


def test_optimal_slof_fixed_point():
    assert pynumpress.optimal_slof_fixed_point(np.array(INTEGERS)) == 14110.0


MZML = """<?xml version="1.0" encoding="utf-8"?>
<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">
  <cvList count="1">
    <cv id="MS" fullName="PSI-MS" URI="psi-ms.obo" version="4.1.0"/>
  </cvList>
  <run id="r">
    <spectrumList count="1">
      <spectrum index="0" id="scan=1" defaultArrayLength="{length}">
        <cvParam cvRef="MS" accession="MS:1000511" name="ms level" value="1"/>
        <binaryDataArrayList count="{count}">
{arrays}        </binaryDataArrayList>
      </spectrum>
    </spectrumList>
  </run>
</mzML>
"""

BINARY_DATA_ARRAY = """\
          <binaryDataArray encodedLength="{encoded_length}">
            <cvParam cvRef="MS" accession="MS:1000523" name="64-bit float"/>
            <cvParam cvRef="MS" accession="{compression[0]}" name="{compression[1]}"/>
            <cvParam cvRef="MS" accession="{kind[0]}" name="{kind[1]}"/>
            <binary>{payload}</binary>
          </binaryDataArray>
"""

MZ_ARRAY = ("MS:1000514", "m/z array")
INTENSITY_ARRAY = ("MS:1000515", "intensity array")

LINEAR_TERM = ("MS:1002312", "MS-Numpress linear prediction compression")
PIC_TERM = ("MS:1002313", "MS-Numpress positive integer compression")
SLOF_TERM = ("MS:1002314", "MS-Numpress short logged float compression")
LINEAR_ZLIB_TERM = (
    "MS:1002746",
    "MS-Numpress linear prediction compression followed by zlib compression",
)
PIC_ZLIB_TERM = (
    "MS:1002747",
    "MS-Numpress positive integer compression followed by zlib compression",
)
SLOF_ZLIB_TERM = (
    "MS:1002748",
    "MS-Numpress short logged float compression followed by zlib compression",
)


@pytest.fixture
def read_spectrum(tmp_path):
    """Read back a one-spectrum file holding the given binary data arrays."""

    def read(length, *arrays):
        xml = ""
        for kind, compression, encoded in arrays:
            payload = base64.b64encode(encoded).decode()
            xml += BINARY_DATA_ARRAY.format(
                kind=kind,
                compression=compression,
                payload=payload,
                encoded_length=len(payload),
            )
        path = tmp_path / "numpress.mzML"
        path.write_text(MZML.format(length=length, count=len(arrays), arrays=xml))
        with Reader(path) as reader:
            return next(iter(reader))

    return read


def plain(encoded_hex):
    return bytes.fromhex(encoded_hex)


def zlibbed(encoded_hex):
    return zlib.compress(plain(encoded_hex))


@pytest.mark.contract
@pytest.mark.parametrize(
    "term, pack",
    [
        pytest.param(LINEAR_TERM, plain, id="plain"),
        pytest.param(LINEAR_ZLIB_TERM, zlibbed, id="zlib"),
    ],
)
def test_read_linear_spectrum(read_spectrum, term, pack):
    spectrum = read_spectrum(4, (MZ_ARRAY, term, pack(LINEAR_INTEGERS)))
    assert_decoded_linear(spectrum.mz, INTEGERS, 1e5)


@pytest.mark.contract
@pytest.mark.parametrize(
    "term, pack",
    [
        pytest.param(PIC_TERM, plain, id="plain"),
        pytest.param(PIC_ZLIB_TERM, zlibbed, id="zlib"),
    ],
)
def test_read_pic_spectrum(read_spectrum, term, pack):
    spectrum = read_spectrum(4, (INTENSITY_ARRAY, term, pack(PIC_INTEGERS)))
    assert_decoded_pic(spectrum.i, INTEGERS)


@pytest.mark.contract
@pytest.mark.parametrize(
    "term, pack",
    [
        pytest.param(SLOF_TERM, plain, id="plain"),
        pytest.param(SLOF_ZLIB_TERM, zlibbed, id="zlib"),
    ],
)
def test_read_slof_spectrum(read_spectrum, term, pack):
    spectrum = read_spectrum(4, (INTENSITY_ARRAY, term, pack(SLOF_FOUR)))
    assert_decoded_slof(spectrum.i, FOUR, 10000.0)


@pytest.mark.contract
@pytest.mark.parametrize(
    "accession_of, name_of, pack",
    [
        pytest.param(LINEAR_TERM, PIC_TERM, plain, id="codec"),
        pytest.param(LINEAR_ZLIB_TERM, LINEAR_TERM, zlibbed, id="zlib"),
        pytest.param(LINEAR_TERM, LINEAR_ZLIB_TERM, plain, id="no zlib"),
    ],
)
def test_read_spectrum_by_compression_accession(
    read_spectrum, accession_of, name_of, pack
):
    """The accession identifies the term, the name is only a label."""
    term = (accession_of[0], name_of[1])
    spectrum = read_spectrum(4, (MZ_ARRAY, term, pack(LINEAR_INTEGERS)))
    assert_decoded_linear(spectrum.mz, INTEGERS, 1e5)


@pytest.mark.contract
def test_read_spectrum_with_a_codec_per_array(read_spectrum):
    spectrum = read_spectrum(
        4,
        (MZ_ARRAY, LINEAR_ZLIB_TERM, zlibbed(LINEAR_INTEGERS)),
        (INTENSITY_ARRAY, SLOF_TERM, plain(SLOF_FOUR)),
    )
    assert_decoded_linear(spectrum.mz, INTEGERS, 1e5)
    assert_decoded_slof(spectrum.i, FOUR, 10000.0)


@pytest.mark.contract
def test_read_linear_spectrum_single_value(read_spectrum):
    spectrum = read_spectrum(1, (MZ_ARRAY, LINEAR_TERM, plain(LINEAR_SINGLE)))
    assert_decoded_linear(spectrum.mz, [100.0], 1e5)
