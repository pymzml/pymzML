"""The synthetic file generator writes mzML that the mzML 1.1 schema accepts.

The schema files in ``schema/`` are copied unchanged from the HUPO-PSI mzML
repository (see ``schema/README.md``), so this checks the generator against
the format's specification, not against pymzML.
"""

from pathlib import Path

import pytest
from lxml import etree

from generator.mzml import write_mzml

SCHEMA_DIR = Path(__file__).parent / "schema"
MZML_NS = {"mzml": "http://psi.hupo.org/ms/mzml"}


@pytest.fixture(scope="module")
def indexed_mzml_schema():
    return etree.XMLSchema(etree.parse(SCHEMA_DIR / "mzML1.1.2_idx.xsd"))


def test_default_file_is_valid_indexed_mzml(tmp_path, indexed_mzml_schema):
    synthetic = write_mzml(tmp_path)

    document = etree.parse(synthetic.path)

    assert indexed_mzml_schema.validate(document), indexed_mzml_schema.error_log


def _spectrum_offsets(content):
    document = etree.fromstring(content)
    return {
        offset.get("idRef"): int(offset.text)
        for offset in document.iterfind(
            "mzml:indexList/mzml:index[@name='spectrum']/mzml:offset", MZML_NS
        )
    }


def test_index_lists_every_spectrum_in_file_order(tmp_path):
    synthetic = write_mzml(tmp_path)

    offsets = _spectrum_offsets(synthetic.path.read_bytes())

    assert list(offsets) == [s.native_id for s in synthetic.spectra]


@pytest.mark.parametrize("position", range(5))
def test_index_offset_points_at_the_spectrum_it_names(tmp_path, position):
    synthetic = write_mzml(tmp_path)
    content = synthetic.path.read_bytes()
    native_id = synthetic.spectra[position].native_id

    offset = _spectrum_offsets(content)[native_id]

    opening_tag = content[offset : content.index(b">", offset)]
    assert opening_tag.startswith(b"<spectrum ")
    assert f'id="{native_id}"'.encode() in opening_tag


def test_index_list_offset_points_at_the_index_list(tmp_path):
    synthetic = write_mzml(tmp_path)
    content = synthetic.path.read_bytes()
    document = etree.fromstring(content)

    index_list_offset = int(
        document.findtext("mzml:indexListOffset", namespaces=MZML_NS)
    )

    assert content[index_list_offset:].startswith(b"<indexList ")
