"""The synthetic file generator writes mzML that the mzML 1.1 schema accepts.

The schema files in ``schema/`` are copied unchanged from the HUPO-PSI mzML
repository (see ``schema/README.md``), so this checks the generator against
the format's specification, not against pymzML.
"""

from pathlib import Path

import pytest
from lxml import etree

from generator.mzml import NATIVE_ID_FORMATS, write_mzml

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


# The native IDs of each format in file order and the PSI-MS term the file
# declares, written out from the PSI-MS definitions (children of MS:1000767)
# instead of taken from the generator.
NATIVE_ID_FORMAT_CASES = {
    "thermo": (
        "MS:1000768",
        [f"controllerType=0 controllerNumber=1 scan={n}" for n in (1, 2, 3, 4, 5)],
    ),
    "thermo_two_controllers": (
        "MS:1000768",
        [
            "controllerType=0 controllerNumber=1 scan=1",
            "controllerType=0 controllerNumber=1 scan=2",
            "controllerType=0 controllerNumber=1 scan=3",
            "controllerType=4 controllerNumber=1 scan=1",
            "controllerType=4 controllerNumber=1 scan=2",
        ],
    ),
    "wiff": (
        "MS:1000770",
        [
            "sample=1 period=1 cycle=1 experiment=1",
            "sample=1 period=1 cycle=1 experiment=2",
            "sample=1 period=1 cycle=2 experiment=1",
            "sample=1 period=1 cycle=2 experiment=2",
            "sample=1 period=1 cycle=3 experiment=1",
        ],
    ),
    "bruker_tdf": (
        "MS:1002818",
        [
            "frame=1 scan=1",
            "frame=1 scan=2",
            "frame=2 scan=1",
            "frame=2 scan=2",
            "frame=3 scan=1",
        ],
    ),
    "waters": (
        "MS:1000769",
        [
            "function=1 process=0 scan=1",
            "function=2 process=0 scan=1",
            "function=1 process=0 scan=2",
            "function=2 process=0 scan=2",
            "function=1 process=0 scan=3",
        ],
    ),
    "scan_number_only": ("MS:1000776", [f"scan={n}" for n in (1, 2, 3, 4, 5)]),
    "peak_list": ("MS:1000774", [f"index={n}" for n in (0, 1, 2, 3, 4)]),
    "custom": ("MS:1000824", [f"CustomID={n} suffix" for n in (1, 2, 3, 4, 5)]),
}


def test_every_native_id_format_has_a_case():
    assert set(NATIVE_ID_FORMAT_CASES) == set(NATIVE_ID_FORMATS)


@pytest.mark.parametrize("native_id_format", NATIVE_ID_FORMAT_CASES)
def test_file_holds_the_native_ids_of_its_format(tmp_path, native_id_format):
    accession, native_ids = NATIVE_ID_FORMAT_CASES[native_id_format]
    synthetic = write_mzml(tmp_path, native_id_format=native_id_format)

    document = etree.fromstring(synthetic.content)

    spectra = document.findall(".//mzml:spectrum", MZML_NS)
    assert [spectrum.get("id") for spectrum in spectra] == native_ids
    source_file_terms = [
        param.get("accession")
        for param in document.iterfind(".//mzml:sourceFile/mzml:cvParam", MZML_NS)
    ]
    assert accession in source_file_terms


@pytest.mark.parametrize("native_id_format", NATIVE_ID_FORMAT_CASES)
def test_only_custom_native_ids_break_the_schema(
    tmp_path, indexed_mzml_schema, native_id_format
):
    """The schema wants ``key=value`` pairs in the id; the custom IDs aren't."""
    synthetic = write_mzml(tmp_path, native_id_format=native_id_format)

    valid = indexed_mzml_schema.validate(etree.fromstring(synthetic.content))

    assert valid is (native_id_format != "custom"), indexed_mzml_schema.error_log
    assert synthetic.schema_valid is valid


def test_unknown_native_id_format_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="native ID format"):
        write_mzml(tmp_path, native_id_format="sciex")
