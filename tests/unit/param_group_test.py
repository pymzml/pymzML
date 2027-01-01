"""cvParams that a spectrum takes from a referenceableParamGroup."""

import base64
import struct

import pytest

import pymzml

ARRAY = """<binaryDataArray encodedLength="12">
<cvParam accession="MS:1000523" name="64-bit float" value=""/>
<cvParam accession="MS:1000576" name="no compression" value=""/>
<cvParam accession="{accession}" name="{name}" value=""/>
<binary>{data}</binary>
</binaryDataArray>"""

DOCUMENT = """<?xml version="1.0" encoding="utf-8"?>
<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">
<referenceableParamGroupList count="2">
<referenceableParamGroup id="level">
<cvParam accession="MS:1000511" name="ms level" value="2"/>
<cvParam accession="MS:1000130" name="positive scan" value=""/>
</referenceableParamGroup>
<referenceableParamGroup id="current">
<cvParam accession="MS:1000285" name="total ion current" value="42"/>
</referenceableParamGroup>
</referenceableParamGroupList>
<run id="run">
<spectrumList count="1">
<spectrum index="0" id="scan=1" defaultArrayLength="1">
<referenceableParamGroupRef ref="level"/>
<referenceableParamGroupRef ref="current"/>
<binaryDataArrayList count="2">
{mz}
{intensity}
</binaryDataArrayList>
</spectrum>
</spectrumList>
</run>
</mzML>
"""


@pytest.fixture
def mzml_path(tmp_path):
    data = base64.b64encode(struct.pack("<d", 100.0)).decode()
    path = tmp_path / "groups.mzML"
    path.write_text(
        DOCUMENT.format(
            mz=ARRAY.format(accession="MS:1000514", name="m/z array", data=data),
            intensity=ARRAY.format(
                accession="MS:1000515", name="intensity array", data=data
            ),
        ),
        encoding="utf-8",
    )
    return str(path)


def iterated(run):
    return next(iter(run))


def by_scan_number(run):
    run[1]  # a second access must not add the params again
    return run[1]


@pytest.mark.parametrize("access", [iterated, by_scan_number])
def test_params_of_every_referenced_group_apply_once(mzml_path, access):
    spectrum = access(pymzml.run.Reader(mzml_path, build_index_from_scratch=True))

    assert spectrum.ms_level == 2
    assert spectrum["positive scan"] is not None
    assert spectrum["total ion current"] == 42.0
    assert spectrum.TIC == 42.0
