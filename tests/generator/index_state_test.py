"""The generator writes every mzML index state: present, absent and malformed.

A file without an mzML index is a plain ``mzML`` document, which the mzML 1.1
schema accepts. A malformed index is deliberately broken; such files are
labelled (``SyntheticFile.schema_valid`` is false) and not checked against
the schema.
"""

import gzip
from pathlib import Path

import pytest
from lxml import etree

from generator.mzml import CONTAINERS, MZML_INDEX_STATES, write_mzml

SCHEMA_DIR = Path(__file__).parent / "schema"
MZML_NS = {"mzml": "http://psi.hupo.org/ms/mzml"}

UNPACK = {
    "plain": bytes,
    "gzip": gzip.decompress,
    "indexed_gzip": gzip.decompress,
    "bytes": bytes,
}


@pytest.fixture(scope="module")
def mzml_schema():
    return etree.XMLSchema(etree.parse(SCHEMA_DIR / "mzML1.1.0.xsd"))


def test_index_states():
    assert MZML_INDEX_STATES == ("present", "absent", "malformed")


@pytest.mark.parametrize("single_line", [False, True], ids=["lines", "single_line"])
@pytest.mark.parametrize("container", CONTAINERS)
def test_file_without_index_is_valid_unindexed_mzml(
    tmp_path, mzml_schema, container, single_line
):
    synthetic = write_mzml(
        tmp_path, container=container, single_line=single_line, mzml_index="absent"
    )

    document = etree.fromstring(UNPACK[container](synthetic.content))

    assert document.tag == "{http://psi.hupo.org/ms/mzml}mzML"
    assert mzml_schema.validate(document), mzml_schema.error_log
    assert synthetic.schema_valid


@pytest.mark.parametrize("single_line", [False, True], ids=["lines", "single_line"])
def test_file_without_index_holds_every_spectrum(tmp_path, single_line):
    synthetic = write_mzml(tmp_path, single_line=single_line, mzml_index="absent")

    document = etree.fromstring(synthetic.content)

    native_ids = [
        spectrum.get("id")
        for spectrum in document.iterfind(".//mzml:spectrum", MZML_NS)
    ]
    assert native_ids == [
        f"controllerType=0 controllerNumber=1 scan={scan}" for scan in range(1, 6)
    ]


def _spectrum_offsets(content):
    document = etree.fromstring(content)
    return {
        offset.get("idRef"): int(offset.text)
        for offset in document.iterfind(
            "mzml:indexList/mzml:index[@name='spectrum']/mzml:offset", MZML_NS
        )
    }


@pytest.mark.parametrize("single_line", [False, True], ids=["lines", "single_line"])
def test_malformed_index_points_every_entry_at_the_first_spectrum(
    tmp_path, single_line
):
    """Every offset is the first spectrum's, as some converters write it."""
    synthetic = write_mzml(tmp_path, single_line=single_line, mzml_index="malformed")
    content = synthetic.content

    offsets = _spectrum_offsets(content)

    assert list(offsets) == [s.native_id for s in synthetic.spectra]
    first = synthetic.spectra[0].native_id
    for offset in offsets.values():
        assert content[offset:].startswith(f'<spectrum index="0" id="{first}"'.encode())


@pytest.mark.parametrize("container", CONTAINERS)
def test_malformed_index_is_labelled(tmp_path, container):
    synthetic = write_mzml(tmp_path, container=container, mzml_index="malformed")

    assert not synthetic.schema_valid


@pytest.mark.parametrize("container", CONTAINERS)
def test_file_with_index_is_labelled_valid(tmp_path, container):
    synthetic = write_mzml(tmp_path, container=container)

    assert synthetic.mzml_index == "present"
    assert synthetic.schema_valid


def test_unknown_index_state_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="mzML index state"):
        write_mzml(tmp_path, mzml_index="missing")
