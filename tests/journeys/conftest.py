"""Shared configuration and fixtures for pymzML journey tests.

Every journey test is marked either ``contract`` or ``characterisation``.
A journey test with neither marker, or with both, stops the run at collection
time, so the classification can't be forgotten (see CONTRIBUTING.rst,
"Markers").
"""

from __future__ import annotations

import base64
import struct
from pathlib import Path

import pytest

import pymzml

JOURNEYS = Path(__file__).parent
CLASSIFICATIONS = ("contract", "characterisation")


def pytest_collection_modifyitems(config, items):
    unclassified = [
        item.nodeid
        for item in items
        if item.path.is_relative_to(JOURNEYS)
        and sum(item.get_closest_marker(name) is not None for name in CLASSIFICATIONS)
        != 1
    ]
    if unclassified:
        raise pytest.UsageError(
            "journey tests need exactly one of the markers "
            f"{' or '.join(CLASSIFICATIONS)}: {', '.join(unclassified)}"
        )


def _encode_float64_array(values: list[float]) -> str:
    """Encode a sequence of floats as uncompressed little-endian IEEE-754 float64 base64."""
    packed = struct.pack(f"<{len(values)}d", *values) if values else b""
    return base64.b64encode(packed).decode("ascii")


@pytest.fixture
def read_synthetic_spectrum(tmp_path: Path):
    """Build a minimal mzML file in tmp_path and return its Spectrum via public Reader."""
    counter = 0

    def _build(
        mzs: list[float],
        intensities: list[float],
        *,
        profile: bool = False,
        ms_level: int = 1,
        measured_precision: float | None = None,
    ) -> pymzml.spec.Spectrum:
        nonlocal counter
        assert len(mzs) == len(intensities)
        counter += 1
        mz_b64 = _encode_float64_array(mzs)
        i_b64 = _encode_float64_array(intensities)
        if profile:
            mode_cv = (
                '<cvParam cvRef="MS" accession="MS:1000128" '
                'name="profile spectrum" value=""/>'
            )
        else:
            mode_cv = (
                '<cvParam cvRef="MS" accession="MS:1000127" '
                'name="centroid spectrum" value=""/>'
            )
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">\n'
            '  <cvList count="1">\n'
            '    <cv id="MS" fullName="PSI-MS" version="4.1.30" '
            'URI="https://raw.githubusercontent.com/HUPO-PSI/psi-ms-CV/master/psi-ms.obo"/>\n'
            "  </cvList>\n"
            '  <run id="synthetic_run">\n'
            '    <spectrumList count="1">\n'
            f'      <spectrum index="0" id="scan=1" defaultArrayLength="{len(mzs)}">\n'
            f'        <cvParam cvRef="MS" accession="MS:1000511" name="ms level" value="{ms_level}"/>\n'
            f"        {mode_cv}\n"
            '        <binaryDataArrayList count="2">\n'
            f'          <binaryDataArray encodedLength="{len(mz_b64)}">\n'
            '            <cvParam cvRef="MS" accession="MS:1000523" name="64-bit float" value=""/>\n'
            '            <cvParam cvRef="MS" accession="MS:1000576" name="no compression" value=""/>\n'
            '            <cvParam cvRef="MS" accession="MS:1000514" name="m/z array" value=""/>\n'
            f"            <binary>{mz_b64}</binary>\n"
            "          </binaryDataArray>\n"
            f'          <binaryDataArray encodedLength="{len(i_b64)}">\n'
            '            <cvParam cvRef="MS" accession="MS:1000523" name="64-bit float" value=""/>\n'
            '            <cvParam cvRef="MS" accession="MS:1000576" name="no compression" value=""/>\n'
            '            <cvParam cvRef="MS" accession="MS:1000515" name="intensity array" value=""/>\n'
            f"            <binary>{i_b64}</binary>\n"
            "          </binaryDataArray>\n"
            "        </binaryDataArrayList>\n"
            "      </spectrum>\n"
            "    </spectrumList>\n"
            "  </run>\n"
            "</mzML>\n"
        )
        mzml_path = tmp_path / f"synthetic_{counter}.mzML"
        mzml_path.write_text(xml, encoding="utf-8")
        reader_kwargs = {}
        if measured_precision is not None:
            reader_kwargs["MS_precisions"] = {ms_level: measured_precision}
        with pymzml.run.Reader(str(mzml_path), **reader_kwargs) as reader:
            return reader[1]

    return _build
