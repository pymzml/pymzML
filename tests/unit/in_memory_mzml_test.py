"""Reading mzML files from ``io.BytesIO``."""

import re
from io import BytesIO

import pytest

from pymzml.run import Reader

pytestmark = pytest.mark.contract

SCANS = [1, 2, 3, 4, 5]


def mzml_bytes(indexed=True, newline="\n", native_id="controllerType=0 scan={}"):
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        "<indexedmzML>",
        '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">',
        f'<run id="r"><spectrumList count="{len(SCANS)}">',
    ]
    offsets = []
    for index, scan in enumerate(SCANS):
        offsets.append(len(newline.join(lines + [""])))
        lines += [
            f'<spectrum index="{index}" id="{native_id.format(scan)}"'
            ' defaultArrayLength="0">',
            '<cvParam accession="MS:1000511" name="ms level" value="1"/>',
            "</spectrum>",
        ]
    lines.append("</spectrumList></run></mzML>")
    if indexed:
        index_list_offset = len(newline.join(lines + [""]))
        lines += ['<indexList count="1">', '<index name="spectrum">']
        lines += [
            f'<offset idRef="{native_id.format(scan)}">{offset}</offset>'
            for scan, offset in zip(SCANS, offsets)
        ]
        lines += ["</index>", "</indexList>"]
        lines.append(f"<indexListOffset>{index_list_offset}</indexListOffset>")
    lines.append("</indexedmzML>")
    return newline.join(lines).encode()


@pytest.mark.parametrize("newline", ["\n", ""], ids=["lines", "single_line"])
def test_iterate_twice(newline):
    reader = Reader(BytesIO(mzml_bytes(newline=newline)))
    assert [spectrum.ID for spectrum in reader] == SCANS
    assert [spectrum.ID for spectrum in reader] == SCANS


@pytest.mark.parametrize("scan", SCANS)
def test_access_by_number(scan):
    assert Reader(BytesIO(mzml_bytes()))[scan].ID == scan


@pytest.mark.parametrize("from_scratch", [False, True])
@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("scan", SCANS)
def test_access_by_native_id(scan, indexed, from_scratch):
    reader = Reader(BytesIO(mzml_bytes(indexed)), build_index_from_scratch=from_scratch)
    assert reader[f"controllerType=0 scan={scan}"].ID == scan


def test_access_during_iteration():
    reader = Reader(BytesIO(mzml_bytes()))
    seen = []
    for spectrum in reader:
        seen.append(spectrum.ID)
        assert reader[4].ID == 4
        assert reader["scan=2"].ID == 2
    assert seen == SCANS


def test_index_regex():
    data = mzml_bytes(native_id="spectrum={}")
    index_regex = re.compile(rb'idRef="spectrum=(?P<ID>\d+)">(?P<offset>\d+)')
    assert 3 not in Reader(BytesIO(data)).info["offset_dict"]
    reader = Reader(BytesIO(data), index_regex=index_regex)
    assert 3 in reader.info["offset_dict"]
    assert reader[3].ID == 3


def test_stream_of_the_caller_stays_open():
    data = mzml_bytes()
    stream = BytesIO(data)
    with Reader(stream) as reader:
        assert reader[1].ID == 1
    assert stream.getvalue() == data
