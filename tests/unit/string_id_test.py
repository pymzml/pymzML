"""Access to spectra and chromatograms by a string ID."""

import gzip

import pytest

from pymzml.run import Reader

pytestmark = pytest.mark.contract


def write_mzml(folder, spectra, chromatograms=(), compress=False):
    """Write an mzML file without an index; spectra maps IDs to extra attributes."""
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0"><run id="r">',
        f'<spectrumList count="{len(spectra)}">',
    ]
    for index, (native_id, attributes) in enumerate(spectra.items()):
        lines += [
            f'<spectrum index="{index}" id="{native_id}" defaultArrayLength="0"'
            f"{attributes}>",
            '<cvParam accession="MS:1000511" name="ms level" value="1"/>',
            "</spectrum>",
        ]
    lines.append(f'</spectrumList><chromatogramList count="{len(chromatograms)}">')
    for index, native_id in enumerate(chromatograms):
        lines += [
            f'<chromatogram index="{index}" id="{native_id}" defaultArrayLength="0">',
            '<cvParam accession="MS:1001473" name="SRM chromatogram" value=""/>',
            "</chromatogram>",
        ]
    lines.append("</chromatogramList></run></mzML>")
    data = "\n".join(lines).encode()
    path = folder / ("test.mzML.gz" if compress else "test.mzML")
    path.write_bytes(gzip.compress(data) if compress else data)
    return str(path)


@pytest.mark.parametrize("compress", [False, True], ids=["plain", "gzip"])
def test_every_spectrum_is_found(tmp_path, compress):
    # The tags are at many different positions relative to the chunks that are read
    native_ids = [f"function=1 process=0 scan={scan}" for scan in range(1, 201)]
    path = write_mzml(tmp_path, dict.fromkeys(native_ids, ""), compress=compress)
    with Reader(path) as reader:
        found = [reader[native_id].id_dict["scan"] for native_id in native_ids]
    assert found == list(range(1, 201))


@pytest.mark.parametrize("compress", [False, True], ids=["plain", "gzip"])
def test_part_of_an_id(tmp_path, compress):
    spectra = dict.fromkeys(["frame=1 scan=1", "frame=2 scan=7"], "")
    path = write_mzml(tmp_path, spectra, compress=compress)
    with Reader(path) as reader:
        assert reader["frame=2"].ID == 7


@pytest.mark.parametrize("compress", [False, True], ids=["plain", "gzip"])
def test_id_with_special_characters(tmp_path, compress):
    spectra = dict.fromkeys(["file=a(1).raw scan=1", "file=a(1)+b.raw scan=2"], "")
    path = write_mzml(tmp_path, spectra, compress=compress)
    with Reader(path) as reader:
        assert reader["file=a(1)+b.raw scan=2"].ID == 2


@pytest.mark.parametrize("compress", [False, True], ids=["plain", "gzip"])
def test_spectrum_tag_with_optional_attributes(tmp_path, compress):
    spectra = {"scan=1": "", "scan=2": ' dataProcessingRef="d"'}
    path = write_mzml(tmp_path, spectra, compress=compress)
    with Reader(path) as reader:
        assert reader["scan=2"].ID == 2


@pytest.mark.parametrize("compress", [False, True], ids=["plain", "gzip"])
def test_every_chromatogram_is_found(tmp_path, compress):
    native_ids = [f"SRM Q1={mz} Q3=100" for mz in range(300, 400)]
    path = write_mzml(tmp_path, {"scan=1": ""}, native_ids, compress=compress)
    with Reader(path) as reader:
        assert [reader[native_id].ID for native_id in native_ids] == native_ids
