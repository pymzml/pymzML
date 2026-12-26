"""Arrays and metadata read through ``Reader``, compared with OpenMS.

OpenMS is an independent mzML parser. ``scripts/generate_expected.py`` wrote
what OpenMS reads from each file below into ``tests/expected/`` (see the README
there); the suite only reads those files, so OpenMS never has to be installed to
run it.
"""

import functools
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from pymzml.run import Reader
from pymzml.spec import Spectrum

TESTS = Path(__file__).parents[1]
DATA = TESTS / "data"
EXPECTED = TESTS / "expected"

# The file OpenMS read, and every committed file that holds the same mzML
# document in another container. The first is read on every PR, the others in
# full_matrix runs.
FILES = {
    "example.mzML": [
        "example.mzML",
        "example.mzML.gz",
        "example.mzML.idx.gz",
        "bla.idx.gz",
    ],
    "mini.chrom.mzML": [
        "mini.chrom.mzML",
        "mini.chrom.mzML.gz",
        "mini.chrom.mzML.idx.gz",
    ],
    "mini_numpress.chrom.mzML": [
        "mini_numpress.chrom.mzML",
        "mini_numpress.chrom.mzML.gz",
        "mini_numpress.chrom.mzML.idx.gz",
    ],
}
SOURCE = {file: source for source, files in FILES.items() for file in files}

# Files with MS-Numpress arrays. Decoding them needs the optional pynumpress;
# without it only their cases are skipped, not the module. That includes their
# metadata cases, because read_with_pymzml() decodes every array of a file.
NUMPRESS = {"mini_numpress.chrom.mzML"}
NEEDS_PYNUMPRESS = pytest.mark.skipif(
    importlib.util.find_spec("pynumpress") is None, reason="needs pynumpress"
)


# Disagreements a person decided in pymzML's disfavour: (file OpenMS read, check,
# native ID or meta value name) -> issue. The cases run as strict expected
# failures, so fixing the bug turns them red until the entry is removed. A
# disagreement not decided here or below is a plain failure.
PYMZML_WRONG = {
    ("example.mzML", "meta value", "preset scan configuration"): (
        483,
        "PSI-MS types the value as a string, pymzML returns a float",
    ),
    ("mini_numpress.chrom.mzML", "chromatogram intensity", "some_test_id"): (
        484,
        "the accession says pic, the name linear; pymzML goes by the name",
    ),
}

# Decided as both right: pymzML returns chromatogram times in the unit the file
# declares, OpenMS converts them to seconds. Seconds per declared unit, by (file
# OpenMS read, native ID); a chromatogram not listed declares seconds. pymzML
# has no accessor for the unit, so a new chromatogram in another unit fails
# test_chromatogram_time_array until it is listed here.
CHROMATOGRAM_TIME_UNIT_SECONDS = {("example.mzML", "TIC"): 60}


def marks(file, check=None, key=None):
    source = SOURCE[file]
    found = []
    if (source, check, key) in PYMZML_WRONG:
        issue, reason = PYMZML_WRONG[source, check, key]
        found.append(pytest.mark.xfail(strict=True, reason=f"#{issue}: {reason}"))
    if file != FILES[source][0]:
        found.append(pytest.mark.full_matrix)
    if source in NUMPRESS:
        found.append(NEEDS_PYNUMPRESS)
    return found


@functools.cache
def expected_metadata(source):
    return json.loads((EXPECTED / f"{source}.json").read_text())


@functools.cache
def expected_arrays(source):
    with np.load(EXPECTED / f"{source}.npz", allow_pickle=False) as arrays:
        return dict(arrays)


def document_sha256(path):
    """SHA-256 of the mzML document, decompressed if the file is gzipped."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def native_id(item):
    """The full native ID: ``Spectrum.ID`` is only the scan number."""
    return item.element.get("id")


# PSI-MS accessions of the cvParams that OpenMS reports as meta values, by the
# name OpenMS gives them. A meta value missing here fails its test, so a new one
# can't go unchecked.
ACCESSIONS = {
    "base peak intensity": "MS:1000505",
    "base peak m/z": "MS:1000504",
    "filter string": "MS:1000512",
    "highest observed m/z": "MS:1000527",
    "lowest observed m/z": "MS:1000528",
    "preset scan configuration": "MS:1000616",
    "total ion current": "MS:1000285",
}


def first_term(spectrum, terms):
    """The name of the first of ``terms`` (accession: name) the spectrum has."""
    return next(
        (name for accession, name in terms.items() if accession in spectrum), None
    )


def read_spectrum(spectrum):
    return {
        "mz": np.array(spectrum.mz),
        "intensity": np.array(spectrum.i),
        "ms_level": spectrum.ms_level,
        "retention_time_seconds": spectrum.scan_time_in_minutes() * 60,
        "polarity": first_term(
            spectrum, {"MS:1000130": "positive", "MS:1000129": "negative"}
        ),
        "spectrum_type": first_term(
            spectrum, {"MS:1000127": "centroid", "MS:1000128": "profile"}
        ),
        "meta_values": {
            name: spectrum.get(accession) for name, accession in ACCESSIONS.items()
        },
        # OpenMS reports a charge or intensity the file doesn't give as 0.
        "precursors": [
            {
                "mz": precursor["mz"],
                "charge": precursor.get("charge", 0),
                "intensity": precursor.get("i", 0.0),
            }
            for precursor in spectrum.selected_precursors
        ],
    }


def read_chromatogram(chromatogram):
    return {
        "time": np.array(chromatogram.time),
        "intensity": np.array(chromatogram.i),
        "chromatogram_type": chromatogram.chromatogram_type,
        # OpenMS reports a precursor or product the file doesn't give as m/z 0.
        "precursor_mz": chromatogram.precursor_mz or 0.0,
        "product_mz": chromatogram.product_mz or 0.0,
    }


@functools.cache
def read_with_pymzml(file):
    """What pymzML reads from the file: spectra and chromatograms by native ID.

    The file is iterated once and every value is copied out, because a
    ``Spectrum`` clears its XML element when it is garbage collected.
    """
    spectra, chromatograms = {}, {}
    with Reader(DATA / file, skip_chromatogram=False) as reader:
        for item in reader:
            if isinstance(item, Spectrum):
                spectra[native_id(item)] = read_spectrum(item)
            else:
                chromatograms[native_id(item)] = read_chromatogram(item)
    return {"spectra": spectra, "chromatograms": chromatograms}


def file_cases():
    return [pytest.param(file, marks=marks(file), id=file) for file in SOURCE]


def item_cases(kind, check=None):
    """One case per file and spectrum (or chromatogram) OpenMS read from it."""
    return [
        pytest.param(
            file,
            item,
            marks=marks(file, check, item["native_id"]),
            id=f"{file} {item['native_id']}",
        )
        for file, source in SOURCE.items()
        for item in expected_metadata(source)[kind]
    ]


def meta_value_cases():
    return [
        pytest.param(
            file,
            spectrum["native_id"],
            meta_name,
            value,
            marks=marks(file, "meta value", meta_name),
            id=f"{file} {spectrum['native_id']} {meta_name}",
        )
        for file, source in SOURCE.items()
        for spectrum in expected_metadata(source)["spectra"]
        for meta_name, value in spectrum["meta_values"].items()
    ]


def assert_equal_as_float32(actual, openms):
    """OpenMS stores intensities as 32-bit floats, rounding to nearest.

    pymzML's values, rounded the same way, must equal them exactly, so a value
    off by more than half a 32-bit step still fails.
    """
    assert openms.dtype == np.float32
    np.testing.assert_array_equal(actual.astype(np.float32), openms)


@pytest.mark.parametrize("file", file_cases())
def test_expected_values_were_generated_from_this_document(file):
    """Expected values go stale when their input changes: regenerate them."""
    provenance = expected_metadata(SOURCE[file])["provenance"]

    assert provenance["input"] == SOURCE[file]
    assert provenance["sha256"] == document_sha256(DATA / file)


@pytest.mark.parametrize("file", file_cases())
def test_spectra_come_in_the_order_openms_reads_them(file):
    expected = [s["native_id"] for s in expected_metadata(SOURCE[file])["spectra"]]

    assert list(read_with_pymzml(file)["spectra"]) == expected


@pytest.mark.parametrize("file", file_cases())
def test_chromatograms_come_in_the_order_openms_reads_them(file):
    expected = [
        c["native_id"] for c in expected_metadata(SOURCE[file])["chromatograms"]
    ]

    assert list(read_with_pymzml(file)["chromatograms"]) == expected


@pytest.mark.parametrize(("file", "expected"), item_cases("spectra"))
def test_spectrum_mz_array(file, expected):
    """Both parsers decode the same 64-bit floats, so they must agree exactly."""
    actual = read_with_pymzml(file)["spectra"][expected["native_id"]]["mz"]
    openms = expected_arrays(SOURCE[file])[f"spectrum {expected['index']} mz"]

    np.testing.assert_array_equal(actual, openms)


@pytest.mark.parametrize(("file", "expected"), item_cases("spectra"))
def test_spectrum_intensity_array(file, expected):
    actual = read_with_pymzml(file)["spectra"][expected["native_id"]]["intensity"]
    openms = expected_arrays(SOURCE[file])[f"spectrum {expected['index']} intensity"]

    assert_equal_as_float32(actual, openms)


@pytest.mark.parametrize(("file", "expected"), item_cases("spectra"))
def test_spectrum_ms_level(file, expected):
    actual = read_with_pymzml(file)["spectra"][expected["native_id"]]["ms_level"]

    assert actual == expected["ms_level"]


@pytest.mark.parametrize(("file", "expected"), item_cases("spectra"))
def test_spectrum_retention_time(file, expected):
    """OpenMS converts retention times to seconds, pymzML to minutes.

    Each rounding is within half a step, a relative 2**-53, and the two sides
    together take at most two: for a file in seconds pymzML divides and the test
    multiplies by 60 while OpenMS keeps the value; for a file in minutes both
    sides multiply once. So they agree within 2**-52.
    """
    spectrum = read_with_pymzml(file)["spectra"][expected["native_id"]]

    assert spectrum["retention_time_seconds"] == pytest.approx(
        expected["retention_time_seconds"], rel=2**-52, abs=0
    )


@pytest.mark.parametrize(("file", "expected"), item_cases("spectra"))
def test_spectrum_polarity(file, expected):
    actual = read_with_pymzml(file)["spectra"][expected["native_id"]]["polarity"]

    assert actual == expected.get("polarity")


@pytest.mark.parametrize(("file", "expected"), item_cases("spectra"))
def test_spectrum_type(file, expected):
    """Centroid or profile."""
    actual = read_with_pymzml(file)["spectra"][expected["native_id"]]["spectrum_type"]

    assert actual == expected.get("spectrum_type")


@pytest.mark.parametrize(("file", "expected"), item_cases("spectra"))
def test_spectrum_precursors(file, expected):
    """m/z, charge and intensity of each selected ion, exactly as in the file."""
    actual = read_with_pymzml(file)["spectra"][expected["native_id"]]["precursors"]

    assert actual == expected["precursors"]


@pytest.mark.parametrize(
    ("file", "spectrum_id", "meta_name", "expected"), meta_value_cases()
)
def test_spectrum_meta_value(file, spectrum_id, meta_name, expected):
    """A cvParam value, of the type PSI-MS gives its term."""
    spectrum = read_with_pymzml(file)["spectra"][spectrum_id]
    actual = spectrum["meta_values"][meta_name]

    assert (type(actual), actual) == (type(expected), expected)


@pytest.mark.parametrize(("file", "expected"), item_cases("chromatograms"))
def test_chromatogram_time_array(file, expected):
    """Both decode the same 64-bit floats; OpenMS gives them in seconds.

    Converting to seconds is at most one multiplication on each side, each
    rounding within a relative 2**-53, so they agree within 2**-52.
    """
    seconds_per_unit = CHROMATOGRAM_TIME_UNIT_SECONDS.get(
        (SOURCE[file], expected["native_id"]), 1
    )
    actual = read_with_pymzml(file)["chromatograms"][expected["native_id"]]["time"]
    openms = expected_arrays(SOURCE[file])[f"chromatogram {expected['index']} time"]

    np.testing.assert_allclose(actual * seconds_per_unit, openms, rtol=2**-52, atol=0)


@pytest.mark.parametrize(
    ("file", "expected"), item_cases("chromatograms", "chromatogram intensity")
)
def test_chromatogram_intensity_array(file, expected):
    chromatogram = read_with_pymzml(file)["chromatograms"][expected["native_id"]]
    openms = expected_arrays(SOURCE[file])[
        f"chromatogram {expected['index']} intensity"
    ]

    assert_equal_as_float32(chromatogram["intensity"], openms)


@pytest.mark.parametrize(("file", "expected"), item_cases("chromatograms"))
def test_chromatogram_type(file, expected):
    chromatogram = read_with_pymzml(file)["chromatograms"][expected["native_id"]]

    assert chromatogram["chromatogram_type"] == expected["chromatogram_type"]


@pytest.mark.parametrize(("file", "expected"), item_cases("chromatograms"))
def test_chromatogram_precursor_and_product(file, expected):
    """Isolation window target m/z of precursor and product, exact as in the file."""
    chromatogram = read_with_pymzml(file)["chromatograms"][expected["native_id"]]

    assert (chromatogram["precursor_mz"], chromatogram["product_mz"]) == (
        expected["precursor_mz"],
        expected["product_mz"],
    )
