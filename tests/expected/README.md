# OpenMS expected values

What OpenMS reads from files in `tests/data`, written by
`scripts/generate_expected.py`. `tests/unit/openms_expected_test.py` compares
pymzML with these files. The suite never runs OpenMS and never needs pyopenms.

For each input `<name>` there are two files:

* `<name>.json`: provenance (OpenMS version, input name, SHA-256 of the mzML
  document, decompressed if gzipped) and the metadata of every spectrum and
  chromatogram, in file order.
* `<name>.npz`: the arrays, keyed `spectrum <index> mz`,
  `spectrum <index> intensity`, `chromatogram <index> time` and
  `chromatogram <index> intensity`.

The values are what OpenMS reports, in OpenMS's conventions: times in seconds,
and intensities as 32-bit floats.

## Regenerating

Never edit these files by hand. After a file in `tests/data` changes (the
checksum test fails), or to add a file, run from the repository root:

    uvx --isolated --python 3.13 --with pyopenms python -I \
        scripts/generate_expected.py tests/data/example.mzML \
        tests/data/mini.chrom.mzML tests/data/mini_numpress.chrom.mzML

A new file also goes into `FILES` in the test. Where OpenMS and pymzML disagree,
a person decides which is right and records it in the test: a strict expected
failure that links a GitHub issue when pymzML is wrong, or a documented
conversion when both are right. A disagreement with no recorded decision fails.
