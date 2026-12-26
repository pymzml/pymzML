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


def test_header_count_is_the_number_of_spectra_by_default(tmp_path):
    synthetic = write_mzml(tmp_path)
    document = etree.fromstring(synthetic.content)

    spectrum_list = document.find(".//mzml:spectrumList", MZML_NS)

    assert spectrum_list.get("count") == "5"


def test_inconsistent_header_count_is_written_as_given(tmp_path, indexed_mzml_schema):
    """The schema doesn't relate the count to the spectra, so the file is valid."""
    synthetic = write_mzml(tmp_path, spectrum_list_count=7)
    document = etree.fromstring(synthetic.content)

    spectrum_list = document.find(".//mzml:spectrumList", MZML_NS)

    assert spectrum_list.get("count") == "7"
    assert len(spectrum_list.findall("mzml:spectrum", MZML_NS)) == 5
    assert indexed_mzml_schema.validate(document), indexed_mzml_schema.error_log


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


@pytest.mark.parametrize(
    ("mzml_index", "schema_valid"),
    [("present", True), ("absent", True), ("malformed", False)],
)
def test_only_a_malformed_index_is_labelled_as_broken(
    tmp_path, mzml_index, schema_valid
):
    synthetic = write_mzml(tmp_path, mzml_index=mzml_index)

    assert synthetic.mzml_index == mzml_index
    assert synthetic.schema_valid is schema_valid


def test_unknown_index_state_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="mzML index state"):
        write_mzml(tmp_path, mzml_index="missing")
