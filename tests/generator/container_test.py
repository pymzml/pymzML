"""The generator writes every container pymzML reads.

Each container holds the same mzML document. Unpacking it with the standard
library (not with pymzML) gives back a document that the mzML 1.1 schema
accepts.
"""

import gzip
import zlib

import pytest
from lxml import etree

from generator.expected_native_ids import NATIVE_IDS
from generator.mzml import CONTAINERS, NATIVE_ID_FORMATS, write_mzml

MZML_NS = {"mzml": "http://psi.hupo.org/ms/mzml"}


# How to get the mzML document back out of each container, without pymzML.
UNPACK = {
    "plain": bytes,
    "gzip": gzip.decompress,
    "indexed_gzip": gzip.decompress,
    "bytes": bytes,
}


def test_every_container_has_an_unpacking_rule():
    assert set(UNPACK) == set(CONTAINERS)


@pytest.mark.parametrize("single_line", [False, True], ids=["lines", "single_line"])
@pytest.mark.parametrize("container", CONTAINERS)
def test_container_holds_valid_indexed_mzml(
    tmp_path, indexed_mzml_schema, container, single_line
):
    synthetic = write_mzml(tmp_path, container=container, single_line=single_line)

    document = etree.fromstring(UNPACK[container](synthetic.content))

    assert indexed_mzml_schema.validate(document), indexed_mzml_schema.error_log


@pytest.mark.parametrize("single_line", [False, True], ids=["lines", "single_line"])
@pytest.mark.parametrize("container", CONTAINERS)
def test_container_without_index_holds_valid_unindexed_mzml(
    tmp_path, mzml_schema, container, single_line
):
    synthetic = write_mzml(
        tmp_path, container=container, single_line=single_line, mzml_index="absent"
    )

    document = etree.fromstring(UNPACK[container](synthetic.content))

    assert document.tag == "{http://psi.hupo.org/ms/mzml}mzML"
    assert mzml_schema.validate(document), mzml_schema.error_log


@pytest.mark.parametrize(
    ("container", "file_name"),
    [
        ("plain", "synthetic.mzML"),
        ("gzip", "synthetic.mzML.gz"),
        ("indexed_gzip", "synthetic.mzML.gz"),
    ],
)
def test_file_container_is_written_under_its_name(tmp_path, container, file_name):
    synthetic = write_mzml(tmp_path, container=container)

    assert synthetic.path == tmp_path / file_name
    assert synthetic.path.read_bytes() == synthetic.content


def gsgr_index(content):
    """Read the GSGR index from the gzip comment field, as GSGW writes it.

    Layout (pymzml/utils/GSGW.py): FLG has FCOMMENT (0x10) set; the comment
    is ``FU\\x01``, one byte identifier width, one byte offset width, then
    identifier/offset pairs, each right-aligned and padded with ``\\xac``
    (``¬`` in latin-1), ended by ``\\x00``.
    """
    assert content[:2] == b"\x1f\x8b"
    assert content[3] & 0x10, "FCOMMENT flag not set"
    assert content[10:13] == b"FU\x01"
    id_width, offset_width = content[13], content[14]
    end = content.index(b"\x00", 15)
    entries = content[15:end]
    assert len(entries) % (id_width + offset_width) == 0
    index = {}
    for start in range(0, len(entries), id_width + offset_width):
        identifier = entries[start : start + id_width].decode("latin-1").lstrip("¬")
        offset = entries[start + id_width : start + id_width + offset_width]
        index[identifier] = int(offset.decode("latin-1").lstrip("¬"))
    return index


def test_gsgr_index_lists_every_scan_number_in_file_order(tmp_path):
    synthetic = write_mzml(tmp_path, container="indexed_gzip")

    index = gsgr_index(synthetic.path.read_bytes())

    assert [key for key in index if key.isdigit()] == ["1", "2", "3", "4", "5"]


@pytest.mark.parametrize("single_line", [False, True], ids=["lines", "single_line"])
@pytest.mark.parametrize("scan_number", range(1, 6))
def test_gsgr_offset_starts_the_spectrum_it_names(tmp_path, scan_number, single_line):
    synthetic = write_mzml(tmp_path, container="indexed_gzip", single_line=single_line)
    content = synthetic.path.read_bytes()
    offset = gsgr_index(content)[str(scan_number)]

    # Each indexed block is its own raw deflate stream starting at the offset.
    block = zlib.decompressobj(-zlib.MAX_WBITS).decompress(content[offset:])

    native_id = synthetic.spectra[scan_number - 1].native_id
    assert block.lstrip().startswith(
        f'<spectrum index="{scan_number - 1}" id="{native_id}"'.encode()
    )
    assert block.rstrip().endswith(b"</spectrum>")


@pytest.mark.parametrize("native_id_format", NATIVE_ID_FORMATS)
@pytest.mark.parametrize("container", CONTAINERS)
def test_container_holds_the_native_ids_of_the_format(
    tmp_path, container, native_id_format
):
    synthetic = write_mzml(
        tmp_path, container=container, native_id_format=native_id_format
    )

    document = etree.fromstring(UNPACK[container](synthetic.content))

    spectra = document.iterfind(".//mzml:spectrum", MZML_NS)
    assert [s.get("id") for s in spectra] == NATIVE_IDS[native_id_format]


@pytest.mark.parametrize(
    ("native_id_format", "last_with_number"),
    [
        (
            "thermo_two_controllers",
            {
                "1": "controllerType=4 controllerNumber=1 scan=1",
                "2": "controllerType=4 controllerNumber=1 scan=2",
                "3": "controllerType=0 controllerNumber=1 scan=3",
            },
        ),
        ("peak_list", {str(n): f"index={n}" for n in range(5)}),
        ("custom", {}),
    ],
)
def test_gsgr_index_keeps_the_last_spectrum_with_each_number(
    tmp_path, native_id_format, last_with_number
):
    """As ``pymzml.utils.utils.index_gzip`` writes it when numbers repeat."""
    synthetic = write_mzml(
        tmp_path, container="indexed_gzip", native_id_format=native_id_format
    )

    named = {}
    for key, offset in gsgr_index(synthetic.content).items():
        if key.isdigit():
            block = zlib.decompressobj(-zlib.MAX_WBITS).decompress(
                synthetic.content[offset:]
            )
            named[key] = etree.fromstring(block.strip()).get("id")

    assert named == last_with_number


@pytest.mark.parametrize("single_line", [False, True], ids=["lines", "single_line"])
def test_malformed_gsgr_index_points_every_entry_at_the_first_spectrum(
    tmp_path, single_line
):
    synthetic = write_mzml(
        tmp_path,
        container="indexed_gzip",
        single_line=single_line,
        gsgr_index="malformed",
        chromatograms=True,
    )

    index = gsgr_index(synthetic.content)

    assert list(index) == [
        "Head",
        *("1", "2", "3", "4", "5"),
        "junk",
        "TIC",
        "SRM SIC 500.25,200.5",
        "tail",
    ]
    for offset in index.values():
        block = zlib.decompressobj(-zlib.MAX_WBITS).decompress(
            synthetic.content[offset:]
        )
        assert block.lstrip().startswith(b'<spectrum index="0"')


def test_malformed_gsgr_index_leaves_the_mzml_document_intact(tmp_path):
    """Only random access is broken: the file unpacks to the same valid mzML."""
    valid = write_mzml(tmp_path, container="indexed_gzip")
    malformed = write_mzml(tmp_path, container="indexed_gzip", gsgr_index="malformed")

    assert malformed.content != valid.content
    assert gzip.decompress(malformed.content) == gzip.decompress(valid.content)
    assert malformed.gsgr_index == "malformed"
    assert malformed.schema_valid is True


def test_unknown_gsgr_index_state_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown GSGR index state"):
        write_mzml(tmp_path, container="indexed_gzip", gsgr_index="absent")


@pytest.mark.parametrize("container", ["plain", "gzip", "bytes"])
def test_malformed_gsgr_index_needs_an_indexed_gzip_file(tmp_path, container):
    with pytest.raises(ValueError, match="has no GSGR index"):
        write_mzml(tmp_path, container=container, gsgr_index="malformed")


def test_bytes_container_writes_no_file(tmp_path):
    synthetic = write_mzml(tmp_path, container="bytes")

    assert synthetic.path is None
    assert list(tmp_path.iterdir()) == []


def test_bytes_source_is_a_fresh_stream_each_time(tmp_path):
    synthetic = write_mzml(tmp_path, container="bytes")

    synthetic.source().read()

    assert synthetic.source().read(5) == b"<?xml"


def test_single_line_document_has_no_line_breaks(tmp_path):
    synthetic = write_mzml(tmp_path, container="bytes", single_line=True)

    content = synthetic.source().read()

    assert b"\n" not in content and b"\r" not in content


@pytest.mark.parametrize("position", range(5))
def test_single_line_index_offset_points_at_the_spectrum_it_names(tmp_path, position):
    synthetic = write_mzml(tmp_path, container="bytes", single_line=True)
    content = synthetic.source().read()
    native_id = synthetic.spectra[position].native_id
    document = etree.fromstring(content)
    offset = int(
        document.find(
            f"mzml:indexList/mzml:index/mzml:offset[@idRef='{native_id}']", MZML_NS
        ).text
    )

    assert content[offset:].startswith(
        f'<spectrum index="{position}" id="{native_id}"'.encode()
    )
