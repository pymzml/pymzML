"""The generator writes binary arrays as 32-bit or 64-bit floats, zlib or not.

Checked with lxml and the standard library, not with pymzML. The expected bytes
are written out here by hand (IEEE 754, little-endian, as mzML wants them).
"""

import base64
import zlib

import pytest
from lxml import etree

from generator.container_test import MZML_NS
from generator.mzml import COMPRESSIONS, PRECISIONS, write_mzml

# The same two peaks in each of the five spectra.
PEAKS = [((1.0, 2.5), (2.5, 1.0))] * 5
ONE = {32: "0000803f", 64: "000000000000f03f"}
TWO_AND_A_HALF = {32: "00002040", 64: "0000000000000440"}

PRECISION_TERMS = {
    32: ("MS:1000521", "32-bit float"),
    64: ("MS:1000523", "64-bit float"),
}
COMPRESSION_TERMS = {
    "none": ("MS:1000576", "no compression"),
    "zlib": ("MS:1000574", "zlib compression"),
}
DECOMPRESS = {"none": bytes, "zlib": zlib.decompress}


def test_every_encoding_has_expected_values():
    assert set(PRECISION_TERMS) == set(PRECISIONS)
    assert set(COMPRESSION_TERMS) == set(COMPRESSIONS)


@pytest.mark.parametrize("compression", COMPRESSION_TERMS)
@pytest.mark.parametrize("precision", PRECISION_TERMS)
def test_arrays_are_written_in_the_encoding_they_declare(
    tmp_path, indexed_mzml_schema, precision, compression
):
    synthetic = write_mzml(
        tmp_path,
        precision=precision,
        compression=compression,
        peaks=PEAKS,
        chromatograms=True,
    )

    document = etree.fromstring(synthetic.content)

    assert indexed_mzml_schema.validate(document), indexed_mzml_schema.error_log
    arrays = document.findall(".//mzml:binaryDataArray", MZML_NS)
    assert len(arrays) == 2 * (5 + 2)  # five spectra and two chromatograms
    for array in arrays:
        params = array.findall("mzml:cvParam", MZML_NS)
        assert [(p.get("accession"), p.get("name")) for p in params[:2]] == [
            PRECISION_TERMS[precision],
            COMPRESSION_TERMS[compression],
        ]
        encoded = array.findtext("mzml:binary", namespaces=MZML_NS)
        assert array.get("encodedLength") == str(len(encoded))
    payloads = [
        DECOMPRESS[compression](
            base64.b64decode(array.findtext("mzml:binary", namespaces=MZML_NS))
        ).hex()
        for array in arrays[:2]
    ]
    one, two_and_a_half = ONE[precision], TWO_AND_A_HALF[precision]
    assert payloads == [one + two_and_a_half, two_and_a_half + one]


def test_arrays_are_uncompressed_64_bit_floats_by_default(tmp_path):
    default = write_mzml(tmp_path)

    explicit = write_mzml(tmp_path, precision=64, compression="none")

    assert default.content == explicit.content


@pytest.mark.parametrize("value", [0.1, 1e300], ids=["inexact", "too_large"])
def test_value_that_32_bits_cannot_hold_is_rejected(tmp_path, value):
    """Otherwise the file would hold other values than ``spectra`` says."""
    peaks = [((value,), (1.0,))] * 5

    with pytest.raises(ValueError, match="32-bit float"):
        write_mzml(tmp_path, precision=32, peaks=peaks)


@pytest.mark.parametrize(
    ("argument", "message"),
    [
        ({"precision": 16}, "precision"),
        ({"compression": "gzip"}, "compression"),
        ({"peaks": PEAKS[:4]}, "5 spectra"),
        ({"peaks": [((1.0, 2.0), (1.0,))] * 5}, "same length"),
    ],
    ids=["precision", "compression", "spectrum_count", "array_length"],
)
def test_impossible_request_is_rejected(tmp_path, argument, message):
    with pytest.raises(ValueError, match=message):
        write_mzml(tmp_path, **argument)
