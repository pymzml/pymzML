"""Access to mzML ``<fileDescription>`` metadata through ``Reader`` (#223).

The expected values are read from the XML of the fixtures and of the synthetic
headers below, so a wrong value or order fails the test.
"""

from pathlib import Path

import pytest

from pymzml.run import Reader

DATA = Path(__file__).parents[1] / "data"

# One header section between the mzML root and an empty spectrum list. Reader
# only looks for the start of the spectrum list after the header.
_DOCUMENT = """\
<?xml version="1.0" encoding="utf-8"?>
<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">
{header}
  <run id="test">
    <spectrumList count="0"/>
  </run>
</mzML>
"""

# fileDescription holds no parameters itself: fileContent, every sourceFile
# and every contact is a param group.
_MULTI_HEADER = """\
  <fileDescription>
    <fileContent>
      <cvParam cvRef="MS" accession="MS:1000579" name="MS1 spectrum" value="1.0" unitCvRef="MS" unitAccession="MS:1000040" unitName="m/z"/>
      <cvParam cvRef="MS" accession="MS:1000580" name="MSn spectrum"/>
      <userParam name="operator" value="Ada"/>
      <referenceableParamGroupRef ref="CommonParams"/>
    </fileContent>
    <sourceFileList count="2">
      <sourceFile id="RAW1" name="first.raw" location="file:///data/first">
        <cvParam cvRef="MS" accession="MS:1000563" name="Thermo RAW file" value=""/>
      </sourceFile>
      <sourceFile id="RAW2" name="second.raw" location="file:///data/second">
        <cvParam cvRef="MS" accession="MS:1000569" name="SHA-1" value="0123456789abcdef"/>
        <userParam name="note" value="second"/>
      </sourceFile>
    </sourceFileList>
    <contact>
      <cvParam cvRef="MS" accession="MS:1000586" name="contact name" value="Ada Lovelace"/>
      <userParam name="email" value="ada@example.org"/>
    </contact>
  </fileDescription>"""

_MULTI_DESCRIPTION = {
    "cv_params": [
        {
            "cvRef": "MS",
            "accession": "MS:1000579",
            "name": "MS1 spectrum",
            "value": "1.0",
            "unitCvRef": "MS",
            "unitAccession": "MS:1000040",
            "unitName": "m/z",
        },
        {"cvRef": "MS", "accession": "MS:1000580", "name": "MSn spectrum"},
    ],
    "user_params": [{"name": "operator", "value": "Ada"}],
    "param_group_refs": ["CommonParams"],
    "source_files": [
        {
            "id": "RAW1",
            "name": "first.raw",
            "location": "file:///data/first",
            "cv_params": [
                {
                    "cvRef": "MS",
                    "accession": "MS:1000563",
                    "name": "Thermo RAW file",
                    "value": "",
                }
            ],
            "user_params": [],
            "param_group_refs": [],
        },
        {
            "id": "RAW2",
            "name": "second.raw",
            "location": "file:///data/second",
            "cv_params": [
                {
                    "cvRef": "MS",
                    "accession": "MS:1000569",
                    "name": "SHA-1",
                    "value": "0123456789abcdef",
                }
            ],
            "user_params": [{"name": "note", "value": "second"}],
            "param_group_refs": [],
        },
    ],
    "contacts": [
        {
            "cv_params": [
                {
                    "cvRef": "MS",
                    "accession": "MS:1000586",
                    "name": "contact name",
                    "value": "Ada Lovelace",
                }
            ],
            "user_params": [{"name": "email", "value": "ada@example.org"}],
            "param_group_refs": [],
        }
    ],
}


def _open(tmp_path, header):
    """Write a document with this header and open it."""
    path = tmp_path / "header.mzML"
    path.write_text(_DOCUMENT.format(header=header), encoding="utf-8")
    return Reader(str(path))


def test_example_file_content_cv_params():
    with Reader(str(DATA / "example.mzML")) as run:
        assert run.file_description["cv_params"] == [
            {
                "cvRef": "MS",
                "accession": "MS:1000579",
                "name": "MS1 spectrum",
                "value": "",
            }
        ]


def test_example_source_file_name_and_location():
    with Reader(str(DATA / "example.mzML")) as run:
        source_file = run.source_files[0]
        assert source_file["id"] == "RAW1"
        assert source_file["name"] == "exp105-01-ds5562-Pos.raw"
        assert source_file["location"] == "file:///C:/Xcalibur/data/exp105"


@pytest.mark.parametrize(
    "file_name", ["example.mzML", "example.mzML.gz", "example.mzML.idx.gz"]
)
def test_example_header_from_containers(file_name):
    with Reader(str(DATA / file_name)) as run:
        assert run.source_files[0]["name"] == "exp105-01-ds5562-Pos.raw"


def test_multiple_params_source_files_and_contact(tmp_path):
    with _open(tmp_path, _MULTI_HEADER) as run:
        assert run.file_description == _MULTI_DESCRIPTION


def test_param_values_are_the_strings_in_the_file(tmp_path):
    with _open(tmp_path, _MULTI_HEADER) as run:
        numbered, unnumbered = run.file_description["cv_params"]
        assert numbered["value"] == "1.0"
        assert isinstance(numbered["value"], str)
        assert "value" not in unnumbered


def test_source_files_matches_file_description(tmp_path):
    with _open(tmp_path, _MULTI_HEADER) as run:
        assert run.source_files == run.file_description["source_files"]


def test_file_without_file_description(tmp_path):
    with _open(tmp_path, "") as run:
        assert run.file_description is None
        assert run.source_files == []
        assert run.get_spectrum_count() == 0


def test_file_description_without_children(tmp_path):
    with _open(tmp_path, "<fileDescription/>") as run:
        assert run.file_description == {
            "cv_params": [],
            "user_params": [],
            "param_group_refs": [],
            "source_files": [],
            "contacts": [],
        }
        assert run.source_files == []


def test_file_description_without_source_file_list(tmp_path):
    header = """\
  <fileDescription>
    <fileContent>
      <cvParam cvRef="MS" accession="MS:1000579" name="MS1 spectrum" value=""/>
    </fileContent>
  </fileDescription>"""
    with _open(tmp_path, header) as run:
        assert run.source_files == []
        assert run.file_description["cv_params"] == [
            {
                "cvRef": "MS",
                "accession": "MS:1000579",
                "name": "MS1 spectrum",
                "value": "",
            }
        ]


def test_source_file_attributes_missing_from_the_file(tmp_path):
    header = """\
  <fileDescription>
    <fileContent/>
    <sourceFileList count="1">
      <sourceFile id="RAW1">
        <cvParam cvRef="MS" accession="MS:1000569" name="SHA-1" value="1234"/>
      </sourceFile>
    </sourceFileList>
  </fileDescription>"""
    with _open(tmp_path, header) as run:
        assert run.source_files == [
            {
                "id": "RAW1",
                "name": None,
                "location": None,
                "cv_params": [
                    {
                        "cvRef": "MS",
                        "accession": "MS:1000569",
                        "name": "SHA-1",
                        "value": "1234",
                    }
                ],
                "user_params": [],
                "param_group_refs": [],
            }
        ]


def test_changing_returned_dict_does_not_change_reader(tmp_path):
    with _open(tmp_path, _MULTI_HEADER) as run:
        description = run.file_description
        description["cv_params"].clear()
        description["source_files"][0]["name"] = "changed.raw"
        description["source_files"].clear()
        assert run.file_description == _MULTI_DESCRIPTION


def test_header_available_before_and_after_spectrum_access():
    with Reader(str(DATA / "example.mzML")) as run:
        expected = run.file_description
        assert run[1].ID == 1
        assert run.file_description == expected
        assert len(list(run)) == run.get_spectrum_count()
        assert run.file_description == expected
