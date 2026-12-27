import base64
import math
import struct
import warnings

import pymzml


def _read_mzml_spectrum(tmp_path, name, mzs, intensities, prec=None):
    def encode(vals):
        if not vals:
            return ""
        return base64.b64encode(struct.pack(f"<{len(vals)}d", *vals)).decode()

    mz_b64 = encode(mzs)
    int_b64 = encode(intensities)
    xml = (
        '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">'
        '<cvList count="1"><cv id="MS" fullName="PSI-MS" version="4.1.30" URI=""/></cvList>'
        f'<run id="r"><spectrumList count="1"><spectrum index="0" id="scan=1" defaultArrayLength="{len(mzs)}">'
        '<cvParam cvRef="MS" accession="MS:1000511" name="ms level" value="1"/>'
        '<cvParam cvRef="MS" accession="MS:1000127" name="centroid spectrum" value=""/>'
        '<binaryDataArrayList count="2">'
        f'<binaryDataArray encodedLength="{len(mz_b64)}"><cvParam cvRef="MS" accession="MS:1000523" name="64-bit float" value=""/>'
        f'<cvParam cvRef="MS" accession="MS:1000576" name="no compression" value=""/>'
        f'<cvParam cvRef="MS" accession="MS:1000514" name="m/z array" value=""/><binary>{mz_b64}</binary></binaryDataArray>'
        f'<binaryDataArray encodedLength="{len(int_b64)}"><cvParam cvRef="MS" accession="MS:1000523" name="64-bit float" value=""/>'
        f'<cvParam cvRef="MS" accession="MS:1000576" name="no compression" value=""/>'
        f'<cvParam cvRef="MS" accession="MS:1000515" name="intensity array" value=""/><binary>{int_b64}</binary></binaryDataArray>'
        '</binaryDataArrayList></spectrum></spectrumList></run></mzML>'
    )
    path = tmp_path / name
    path.write_text(xml)
    kwargs = {"MS_precisions": {1: prec}} if prec is not None else {}
    with pymzml.run.Reader(str(path), **kwargs) as reader:
        return reader[1]


def test_similarity_to_empty_mzml_spectra_returns_zero_without_warning(tmp_path):
    nonempty = _read_mzml_spectrum(tmp_path, "nonempty.mzML", [100.0, 200.0], [3.0, 4.0])
    empty = _read_mzml_spectrum(tmp_path, "empty.mzML", [], [])

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert empty.similarity_to(nonempty) == 0.0
        assert nonempty.similarity_to(empty) == 0.0
        assert empty.similarity_to(empty) == 0.0
        assert math.isclose(nonempty.similarity_to(nonempty), 1.0)

    runtime_warnings = [w for w in caught if issubclass(w.category, RuntimeWarning)]
    assert not runtime_warnings


def test_has_overlapping_peak_detects_lower_and_upper_neighbors(tmp_path):
    spec = _read_mzml_spectrum(
        tmp_path,
        "overlap.mzML",
        [300.0, 499.98, 500.0],
        [100.0, 150.0, 200.0],
        prec=1e-4,
    )

    assert spec.has_overlapping_peak(500.0) is True
    assert spec.has_overlapping_peak(499.98) is True
    assert spec.has_overlapping_peak(300.0) is False
