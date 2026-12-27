"""The generator writes LF or CRLF line endings, as files from Windows have them.

What matters to a reader is that every byte offset in the file counts the
carriage returns too, so the offsets are checked against the bytes written.
"""

import hashlib
import re
import zlib

import pytest
from lxml import etree

from generator.container_test import UNPACK, gsgr_index
from generator.mzml import CONTAINERS, write_mzml
from generator.schema_test import MZML_NS, index_offsets


@pytest.mark.parametrize("mzml_index", ["present", "absent"])
@pytest.mark.parametrize("container", CONTAINERS)
def test_every_line_ends_in_crlf(tmp_path, container, mzml_index):
    synthetic = write_mzml(
        tmp_path,
        container=container,
        mzml_index=mzml_index,
        chromatograms=True,
        line_ending="crlf",
    )

    document = UNPACK[container](synthetic.content)

    assert document.count(b"\r\n") > 100
    assert re.search(rb"(?<!\r)\n|\r(?!\n)", document) is None


def test_crlf_document_differs_from_the_lf_one_in_line_endings_only(tmp_path):
    """Without an mzML index, so there are no offsets or checksum to differ."""
    lf = write_mzml(tmp_path, mzml_index="absent", chromatograms=True)
    crlf = write_mzml(
        tmp_path, mzml_index="absent", chromatograms=True, line_ending="crlf"
    )

    assert crlf.content.replace(b"\r\n", b"\n") == lf.content


@pytest.mark.parametrize("line_ending", ["lf", "crlf"])
def test_file_is_labelled_with_its_line_ending(tmp_path, line_ending):
    synthetic = write_mzml(tmp_path, line_ending=line_ending)

    assert synthetic.line_ending == line_ending


@pytest.mark.parametrize("container", CONTAINERS)
def test_crlf_file_is_valid_indexed_mzml(tmp_path, indexed_mzml_schema, container):
    synthetic = write_mzml(
        tmp_path, container=container, chromatograms=True, line_ending="crlf"
    )

    document = etree.fromstring(UNPACK[container](synthetic.content))

    assert synthetic.schema_valid
    assert indexed_mzml_schema.validate(document), indexed_mzml_schema.error_log


def test_crlf_file_without_index_is_valid_mzml(tmp_path, mzml_schema):
    synthetic = write_mzml(tmp_path, mzml_index="absent", line_ending="crlf")

    document = etree.fromstring(synthetic.content)

    assert mzml_schema.validate(document), mzml_schema.error_log


@pytest.mark.parametrize("name", ["spectrum", "chromatogram"])
def test_mzml_index_offsets_count_the_carriage_returns(tmp_path, name):
    synthetic = write_mzml(tmp_path, chromatograms=True, line_ending="crlf")

    offsets = index_offsets(synthetic.content, name)

    assert len(offsets) == {"spectrum": 5, "chromatogram": 2}[name]
    for position, (native_id, offset) in enumerate(offsets.items()):
        assert synthetic.content[offset:].startswith(
            f'<{name} index="{position}" id="{native_id}"'.encode()
        )


def test_index_list_offset_counts_the_carriage_returns(tmp_path):
    content = write_mzml(tmp_path, line_ending="crlf").content
    document = etree.fromstring(content)

    index_list_offset = int(
        document.findtext("mzml:indexListOffset", namespaces=MZML_NS)
    )

    assert content[index_list_offset:].startswith(b"<indexList ")


def test_checksum_covers_the_carriage_returns(tmp_path):
    content = write_mzml(tmp_path, line_ending="crlf").content
    document = etree.fromstring(content)
    # The checksum covers the file up to and including this tag.
    tag = b"<fileChecksum>"
    checksummed = content[: content.index(tag) + len(tag)]

    assert (
        document.findtext("mzml:fileChecksum", namespaces=MZML_NS)
        == hashlib.sha1(checksummed).hexdigest()
    )


@pytest.mark.parametrize("scan_number", range(1, 6))
def test_gsgr_offset_starts_the_crlf_spectrum_it_names(tmp_path, scan_number):
    synthetic = write_mzml(tmp_path, container="indexed_gzip", line_ending="crlf")
    offset = gsgr_index(synthetic.content)[str(scan_number)]

    block = zlib.decompressobj(-zlib.MAX_WBITS).decompress(synthetic.content[offset:])

    assert block.startswith(f'<spectrum index="{scan_number - 1}"'.encode())
    assert block.rstrip().endswith(b"</spectrum>")
    assert b"\r\n" in block


def test_unknown_line_ending_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown line ending"):
        write_mzml(tmp_path, line_ending="cr")


def test_single_line_document_has_no_crlf_variant(tmp_path):
    with pytest.raises(ValueError, match="no line endings"):
        write_mzml(tmp_path, single_line=True, line_ending="crlf")
