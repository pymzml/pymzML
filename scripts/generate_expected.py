"""Write what OpenMS reads from mzML files as expected values for the tests.

OpenMS is the independent parser that ``tests/unit/openms_expected_test.py``
compares pymzML with. Its output is committed to ``tests/expected/``; the test
suite never runs this script and never needs pyopenms. Run it from the
repository root after adding or changing a file in ``tests/data``:

    uvx --isolated --python 3.13 --with pyopenms python -I \\
        scripts/generate_expected.py tests/data/example.mzML [more files ...]

For each input ``<name>`` it writes, into ``tests/expected/`` unless ``--out``
says otherwise:

* ``<name>.json``: provenance (OpenMS version, input name, SHA-256 of the
  mzML document, decompressed if the file is gzipped) and the metadata of each
  spectrum and chromatogram, in file order.
* ``<name>.npz``: the arrays, keyed ``spectrum <index> mz``,
  ``spectrum <index> intensity``, ``chromatogram <index> time`` and
  ``chromatogram <index> intensity``.

Values are written as OpenMS reports them, also where OpenMS converts them:
retention times and chromatogram times are in seconds, and intensities are
32-bit floats, the type OpenMS stores them in. A precursor's charge and
intensity, and a chromatogram's precursor and product m/z, are 0 where the file
gives none: OpenMS can't tell the two apart. Any other value OpenMS does not
report is left out rather than written as null. Running the script twice on the same input
writes identical files.
"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pyopenms

REPOSITORY = Path(__file__).resolve().parents[1]

POLARITY = {
    pyopenms.IonSource.Polarity.POSITIVE: "positive",
    pyopenms.IonSource.Polarity.NEGATIVE: "negative",
}
SPECTRUM_TYPE = {
    pyopenms.SpectrumSettings.SpectrumType.CENTROID: "centroid",
    pyopenms.SpectrumSettings.SpectrumType.PROFILE: "profile",
}


def document_sha256(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def meta_values(item):
    keys = []
    item.getKeys(keys)
    names = [key.decode() if isinstance(key, bytes) else key for key in keys]
    values = {}
    for name in names:
        value = item.getMetaValue(name)
        values[name] = value.decode() if isinstance(value, bytes) else value
    return values


def spectrum_metadata(index, spectrum):
    metadata = {
        "index": index,
        "native_id": spectrum.getNativeID(),
        "ms_level": spectrum.getMSLevel(),
        "retention_time_seconds": spectrum.getRT(),
        "meta_values": meta_values(spectrum),
        "precursors": [
            {
                "mz": precursor.getMZ(),
                "charge": precursor.getCharge(),
                "intensity": precursor.getIntensity(),
            }
            for precursor in spectrum.getPrecursors()
        ],
    }
    polarity = POLARITY.get(spectrum.getInstrumentSettings().getPolarity())
    if polarity is not None:
        metadata["polarity"] = polarity
    spectrum_type = SPECTRUM_TYPE.get(spectrum.getType())
    if spectrum_type is not None:
        metadata["spectrum_type"] = spectrum_type
    return metadata


def chromatogram_metadata(index, chromatogram):
    return {
        "index": index,
        "native_id": chromatogram.getNativeID(),
        # The PSI-MS term name, e.g. "total ion current chromatogram".
        "chromatogram_type": chromatogram.getChromatogramType()
        .name.lower()
        .replace("_", " "),
        "precursor_mz": chromatogram.getPrecursor().getMZ(),
        "product_mz": chromatogram.getProduct().getMZ(),
    }


def read(path):
    experiment = pyopenms.MSExperiment()
    pyopenms.MzMLFile().load(str(path), experiment)
    metadata = {
        "provenance": {
            "generator": "scripts/generate_expected.py",
            "openms_version": pyopenms.VersionInfo.getVersion(),
            "pyopenms_version": pyopenms.__version__,
            "input": path.name,
            "sha256": document_sha256(path),
        },
        "spectra": [],
        "chromatograms": [],
    }
    arrays = {}
    for index, spectrum in enumerate(experiment.getSpectra()):
        metadata["spectra"].append(spectrum_metadata(index, spectrum))
        mz, intensity = spectrum.get_peaks()
        arrays[f"spectrum {index} mz"] = mz
        arrays[f"spectrum {index} intensity"] = intensity
    for index, chromatogram in enumerate(experiment.getChromatograms()):
        metadata["chromatograms"].append(chromatogram_metadata(index, chromatogram))
        time, intensity = chromatogram.get_peaks()
        arrays[f"chromatogram {index} time"] = time
        arrays[f"chromatogram {index} intensity"] = intensity
    return metadata, arrays


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("inputs", nargs="+", type=Path, help="mzML files")
    parser.add_argument("--out", type=Path, default=REPOSITORY / "tests" / "expected")
    arguments = parser.parse_args()
    arguments.out.mkdir(parents=True, exist_ok=True)
    for path in arguments.inputs:
        metadata, arrays = read(path)
        target = arguments.out / path.name
        Path(f"{target}.json").write_text(
            json.dumps(metadata, indent=1, sort_keys=True) + "\n"
        )
        np.savez_compressed(f"{target}.npz", **arrays)
        print(f"{path} -> {target}.json, {target}.npz")


if __name__ == "__main__":
    main()
