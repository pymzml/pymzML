"""Round trip journeys: files pymzML wrote as indexed gzip, read with ``Reader``.

Indexed gzip (GSGR) is pymzML's own format. Here a generated file is converted
with ``index_gzip``, pymzML's writer for it, and read back with random access.
The access journeys in ``access_test.py`` read the format as the generator
writes it, so between them they check the writer and the reader separately.

Only what comes back through ``Reader`` is checked, never the header or index
bytes. Known bugs are strict xfails that name the exception raised today, so
either way of fixing one (reading the file correctly, or refusing to write it)
turns the run red until the test is updated.
"""

import gzip
import zlib
from typing import NamedTuple
from xml.etree.ElementTree import ParseError

import pytest

import pymzml
from generator.expected_chromatograms import CHROMATOGRAMS
from generator.expected_native_ids import NATIVE_IDS
from generator.mzml import write_mzml
from journeys.variants import native_id
from pymzml.utils.utils import index_gzip

THERMO_IDS = NATIVE_IDS["thermo"]
TIC, SRM = CHROMATOGRAMS


def convert(synthetic, **kwargs):
    """Convert ``synthetic`` to indexed gzip; return the new file's path.

    ``kwargs`` are passed on to ``index_gzip``.
    """
    converted = synthetic.path.with_name("converted.mzML.gz")
    index_gzip(str(synthetic.path), str(converted), **kwargs)
    return converted


def replace_in_file(synthetic, old, new):
    """Replace text that occurs once in the plain mzML file (without an index)."""
    content = synthetic.path.read_bytes()
    assert content.count(old.encode()) == 1
    synthetic.path.write_bytes(content.replace(old.encode(), new.encode()))


def known_bug(issue, raises):
    return pytest.mark.xfail(strict=True, raises=raises, reason=issue)


class Peaks(NamedTuple):
    mz: list
    intensity: list


# The peaks of the five spectra in every generated file, in file order.
PEAKS = [
    Peaks([101.0, 201.5, 301.25], [10.0, 20.0, 5.0]),
    Peaks([102.0, 202.5, 302.25], [20.0, 40.0, 5.0]),
    Peaks([103.0, 203.5, 303.25], [30.0, 60.0, 5.0]),
    Peaks([104.0, 204.5, 304.25], [40.0, 80.0, 5.0]),
    Peaks([105.0, 205.5, 305.25], [50.0, 100.0, 5.0]),
]


@pytest.mark.characterisation
@pytest.mark.parametrize("position", range(5))
@pytest.mark.parametrize(
    ("native_id_format", "first_scan_number"),
    [("thermo", 1), ("scan_number_only", 1), ("peak_list", 0)],
)
@pytest.mark.parametrize("container", ["plain", "gzip"])
def test_every_spectrum_is_read_back_by_scan_number(
    tmp_path, container, native_id_format, first_scan_number, position
):
    """Characterisation because it relies on integer = scan number."""
    converted = convert(
        write_mzml(tmp_path, container=container, native_id_format=native_id_format)
    )

    with pymzml.run.Reader(converted) as reader:
        spectrum = reader[first_scan_number + position]

    assert native_id(spectrum) == NATIVE_IDS[native_id_format][position]
    assert list(spectrum.mz) == PEAKS[position].mz
    assert list(spectrum.i) == PEAKS[position].intensity


def formats_with_failures(issue_by_format):
    """Every native ID format, those in ``issue_by_format`` marked as known bugs."""
    return [
        pytest.param(name, marks=issue_by_format.get(name, ())) for name in NATIVE_IDS
    ]


# Numeric-ending native IDs are indexed by scan number instead of native ID (#486);
# 17-character custom native IDs exceed index_gzip's default idx_len=8 (#503).
NATIVE_ID_FAILURES = {
    **{name: known_bug("#486", raises=KeyError) for name in NATIVE_IDS},
    "custom": known_bug("#503", raises=KeyError),
}


@pytest.mark.contract
@pytest.mark.parametrize("position", range(5))
@pytest.mark.parametrize("native_id_format", formats_with_failures(NATIVE_ID_FAILURES))
def test_every_spectrum_is_read_back_by_native_id(tmp_path, native_id_format, position):
    requested = NATIVE_IDS[native_id_format][position]
    converted = convert(write_mzml(tmp_path, native_id_format=native_id_format))

    with pymzml.run.Reader(converted) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested


@pytest.mark.contract
@pytest.mark.parametrize("position", range(5))
def test_custom_native_id_spectrum_is_read_back_when_idx_len_fits(tmp_path, position):
    requested = NATIVE_IDS["custom"][position]
    converted = convert(write_mzml(tmp_path, native_id_format="custom"), idx_len=20)

    with pymzml.run.Reader(converted) as reader:
        spectrum = reader[requested]

    assert native_id(spectrum) == requested
    assert list(spectrum.mz) == PEAKS[position].mz
    assert list(spectrum.i) == PEAKS[position].intensity


@pytest.mark.contract
def test_short_non_numeric_native_id_is_read_back_with_default_idx_len(tmp_path):
    synthetic = write_mzml(tmp_path, mzml_index="absent")
    for idx, thermo_id in enumerate(THERMO_IDS, start=1):
        replace_in_file(synthetic, f'id="{thermo_id}"', f'id="spec_{idx}"')
    converted = convert(synthetic)

    with pymzml.run.Reader(converted) as reader:
        for idx in range(1, 6):
            spectrum = reader[f"spec_{idx}"]
            assert native_id(spectrum) == f"spec_{idx}"
            assert list(spectrum.mz) == PEAKS[idx - 1].mz


@pytest.mark.contract
@pytest.mark.parametrize("native_id_format", list(NATIVE_IDS))
def test_iteration_yields_every_spectrum_once_in_file_order(tmp_path, native_id_format):
    converted = convert(write_mzml(tmp_path, native_id_format=native_id_format))

    with pymzml.run.Reader(converted) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == NATIVE_IDS[native_id_format]


@pytest.mark.contract
@pytest.mark.parametrize(
    ("idx_len", "chromatogram_id"),
    [
        (8, TIC),
        pytest.param(8, SRM, marks=known_bug("#503", raises=KeyError)),
        (20, TIC),
        (20, SRM),
    ],
)
def test_chromatogram_is_read_back_by_id(tmp_path, idx_len, chromatogram_id):
    """8 characters per ID is ``index_gzip``'s default; the SRM ID has 20."""
    converted = convert(write_mzml(tmp_path, chromatograms=True), idx_len=idx_len)

    with pymzml.run.Reader(converted) as reader:
        chromatogram = reader[chromatogram_id]

    assert native_id(chromatogram) == chromatogram_id
    assert list(chromatogram.time) == CHROMATOGRAMS[chromatogram_id].time
    assert list(chromatogram.i) == CHROMATOGRAMS[chromatogram_id].intensity


@known_bug("#503", raises=KeyError)
@pytest.mark.contract
def test_offsets_wider_than_the_index_fields_are_read_back(tmp_path):
    """The space reserved for the index puts every block past offset 9999.

    So the offsets have five digits, one more than fits. With the default of 8
    the same happens in files of about 100 MB.
    """
    converted = convert(write_mzml(tmp_path), idx_len=4, max_idx=10000)

    with pymzml.run.Reader(converted) as reader:
        spectrum = reader[1]

    assert native_id(spectrum) == THERMO_IDS[0]


@known_bug("#506", raises=ParseError)
@pytest.mark.contract
def test_file_with_more_blocks_than_max_idx_keeps_every_spectrum(tmp_path):
    """The file needs 7 blocks: the header, five spectra and the rest."""
    converted = convert(write_mzml(tmp_path), max_idx=4)

    with pymzml.run.Reader(converted) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == THERMO_IDS


@known_bug("#508", raises=KeyError)
@pytest.mark.characterisation
def test_single_line_file_is_read_back_by_scan_number(tmp_path):
    converted = convert(write_mzml(tmp_path, single_line=True))

    with pymzml.run.Reader(converted) as reader:
        spectrum = reader[3]

    assert native_id(spectrum) == THERMO_IDS[2]


@known_bug("#509", raises=UnicodeEncodeError)
@pytest.mark.contract
def test_file_with_non_ascii_text_is_read_back(tmp_path):
    """The source file is called ``run–1.raw``, in UTF-8 as the file declares."""
    synthetic = write_mzml(tmp_path, mzml_index="absent")
    replace_in_file(synthetic, "synthetic.raw", "run–1.raw")
    converted = convert(synthetic)

    with pymzml.run.Reader(converted) as reader:
        native_ids = [native_id(spectrum) for spectrum in reader]

    assert native_ids == THERMO_IDS


@known_bug("#510", raises=ValueError)
@pytest.mark.characterisation
def test_scan_numbers_out_of_order_are_read_back(tmp_path):
    """The scan numbers in the file are 2, 1, 3, 4, 5."""
    synthetic = write_mzml(tmp_path, mzml_index="absent")
    replace_in_file(synthetic, 'scan=1"', 'scan=first"')
    replace_in_file(synthetic, 'scan=2"', 'scan=1"')
    replace_in_file(synthetic, 'scan=first"', 'scan=2"')
    converted = convert(synthetic)

    with pymzml.run.Reader(converted) as reader:
        spectrum = reader[1]

    assert native_id(spectrum) == THERMO_IDS[0]
    assert list(spectrum.mz) == PEAKS[1].mz


def damage_second_member(path):
    """Overwrite the checksum of the file's second gzip member (spectrum 1)."""
    content = path.read_bytes()
    rest = content
    for _ in range(2):
        member = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
        member.decompress(rest)
        rest = member.unused_data
    end = len(content) - len(rest)
    checksum = slice(end - 8, end - 4)
    damaged = bytes(byte ^ 0xFF for byte in content[checksum])
    path.write_bytes(content[: end - 8] + damaged + content[end - 4 :])


@pytest.mark.contract
def test_random_access_does_not_read_the_spectra_before(tmp_path):
    """Spectrum 1 is damaged, so reading through the file fails; the index doesn't.

    A reader that searched the file from the start would pass the other tests.
    Spectrum 1 is padded so that opening the file doesn't reach the damage.
    """
    synthetic = write_mzml(tmp_path, mzml_index="absent")
    first_tag = f'id="{THERMO_IDS[0]}" defaultArrayLength="3">\n'
    replace_in_file(synthetic, first_tag, f"{first_tag}<!--{' ' * 2_000_000}-->\n")
    converted = convert(synthetic)
    damage_second_member(converted)

    with pymzml.run.Reader(converted) as reader:
        assert native_id(reader[5]) == THERMO_IDS[4]
        with pytest.raises(gzip.BadGzipFile):
            list(reader)
