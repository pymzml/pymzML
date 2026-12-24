"""Access by ID in small mzML files that have no index."""

import pytest

from pymzml.run import Reader

pytestmark = pytest.mark.contract


def write_mzml(folder, ids, padding):
    path = folder / "unindexed.mzML"
    spectra = "".join(
        f'<spectrum index="{index}" id="{native_id}" defaultArrayLength="0">\n'
        f'<userParam name="padding" value="{"x" * padding}"/>\n'
        "</spectrum>\n"
        for index, native_id in enumerate(ids)
    )
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">'
        f'<run id="r">\n<spectrumList count="{len(ids)}">\n'
        f"{spectra}</spectrumList></run></mzML>\n",
        encoding="utf-8",
        newline="\n",
    )
    return str(path)


@pytest.mark.parametrize("scan", range(1, 6))
def test_getitem_in_a_small_file(tmp_path, scan):
    path = write_mzml(tmp_path, [f"scan={k}" for k in range(1, 6)], padding=1000)
    with Reader(path) as reader:
        assert reader[scan].ID == scan


def test_jump_that_lands_inside_a_spectrum_tag(tmp_path):
    # with this size a jump to ID 299 lands one byte after the "<"
    path = write_mzml(tmp_path, [f"scan={k}" for k in range(1, 301)], padding=1000)
    with Reader(path) as reader:
        assert reader[299].ID == 299


def test_open_a_small_file_with_a_non_numeric_id(tmp_path):
    path = write_mzml(tmp_path, ["scan=1", "blank"], padding=10)
    with Reader(path) as reader:
        assert reader[1].ID == 1
