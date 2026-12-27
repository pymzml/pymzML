"""The generator writes chromatograms, including a TIC, when asked to.

Checked with lxml and the standard library, not with pymzML. The expected
chromatograms are written out here by hand, not taken from the generator.
"""

import base64
import struct
import zlib

import pytest
from lxml import etree

from generator.container_test import MZML_NS, UNPACK, gsgr_index
from generator.expected_chromatograms import CHROMATOGRAMS
from generator.mzml import CONTAINERS, write_mzml

IDS = list(CHROMATOGRAMS)
LAYOUTS = pytest.mark.parametrize(
    "single_line", [False, True], ids=["lines", "single_line"]
)


def _document(synthetic, container="plain"):
    return etree.fromstring(UNPACK[container](synthetic.content))


def test_no_chromatograms_by_default(tmp_path):
    synthetic = write_mzml(tmp_path)

    assert synthetic.chromatograms == ()
    assert _document(synthetic).find(".//mzml:chromatogramList", MZML_NS) is None


@LAYOUTS
@pytest.mark.parametrize("container", CONTAINERS)
def test_file_with_chromatograms_is_valid_indexed_mzml(
    tmp_path, indexed_mzml_schema, container, single_line
):
    synthetic = write_mzml(
        tmp_path, container=container, single_line=single_line, chromatograms=True
    )

    document = _document(synthetic, container)

    assert indexed_mzml_schema.validate(document), indexed_mzml_schema.error_log
    chromatogram_list = document.find(".//mzml:chromatogramList", MZML_NS)
    assert [c.get("id") for c in chromatogram_list] == IDS
    assert chromatogram_list.get("count") == "2"


def test_file_with_chromatograms_and_no_index_is_valid_mzml(tmp_path, mzml_schema):
    synthetic = write_mzml(tmp_path, mzml_index="absent", chromatograms=True)

    document = _document(synthetic)

    assert mzml_schema.validate(document), mzml_schema.error_log
    assert [
        c.get("id") for c in document.iterfind(".//mzml:chromatogram", MZML_NS)
    ] == IDS


@pytest.mark.parametrize("chromatogram_id", IDS)
def test_chromatogram_holds_its_type_and_arrays(tmp_path, chromatogram_id):
    synthetic = write_mzml(tmp_path, chromatograms=True)
    expected = CHROMATOGRAMS[chromatogram_id]

    chromatogram = _document(synthetic).find(
        f".//mzml:chromatogram[@id='{chromatogram_id}']", MZML_NS
    )

    terms = [p.get("accession") for p in chromatogram.iterfind("mzml:cvParam", MZML_NS)]
    assert terms == [expected.type_accession]
    arrays = []
    for binary in chromatogram.iterfind(".//mzml:binary", MZML_NS):
        data = base64.b64decode(binary.text)
        arrays.append(list(struct.unpack(f"<{len(data) // 8}d", data)))
    assert arrays == [expected.time, expected.intensity]


def _index_offsets(document):
    return {
        offset.get("idRef"): int(offset.text)
        for offset in document.iterfind(
            "mzml:indexList/mzml:index[@name='chromatogram']/mzml:offset", MZML_NS
        )
    }


@LAYOUTS
@pytest.mark.parametrize("position", range(2))
def test_index_offset_points_at_the_chromatogram_it_names(
    tmp_path, position, single_line
):
    synthetic = write_mzml(tmp_path, single_line=single_line, chromatograms=True)

    offsets = _index_offsets(_document(synthetic))

    assert list(offsets) == IDS
    assert synthetic.content[offsets[IDS[position]] :].startswith(
        f'<chromatogram index="{position}" id="{IDS[position]}"'.encode()
    )


def test_malformed_index_points_chromatograms_at_the_first_spectrum(tmp_path):
    synthetic = write_mzml(tmp_path, mzml_index="malformed", chromatograms=True)

    offsets = _index_offsets(_document(synthetic))

    assert list(offsets) == IDS
    for offset in offsets.values():
        assert synthetic.content[offset:].startswith(b'<spectrum index="0"')


@LAYOUTS
@pytest.mark.parametrize("chromatogram_id", IDS)
def test_gsgr_offset_starts_the_chromatogram_it_names(
    tmp_path, chromatogram_id, single_line
):
    synthetic = write_mzml(
        tmp_path,
        container="indexed_gzip",
        single_line=single_line,
        chromatograms=True,
    )
    offset = gsgr_index(synthetic.content)[chromatogram_id]

    block = zlib.decompressobj(-zlib.MAX_WBITS).decompress(synthetic.content[offset:])

    assert etree.fromstring(block.strip()).get("id") == chromatogram_id


def test_gsgr_index_has_the_blocks_index_gzip_writes(tmp_path):
    """``index_gzip`` ends a file with chromatograms with a ``tail`` block."""
    synthetic = write_mzml(tmp_path, container="indexed_gzip", chromatograms=True)

    assert list(gsgr_index(synthetic.content)) == [
        "Head",
        *("1", "2", "3", "4", "5"),
        "junk",
        *IDS,
        "tail",
    ]
