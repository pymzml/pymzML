
Contribution Guidelines
#######################

*pymzML - an interface between Python and mzML Mass spectrometry Files*

Summary
*******

In general, contribution to pymzML is very welcome! Feel free to fork and/or clone
pymzML. If you want to improve code or contribute new features/tools/algorithms
please read these guidelines first. If something is unclear please contact one
of the authors for help or let us know via e.g. an issue.

We are happy to include your name to the list of contributors in the `README`_.
Drop a line to one of the developers if you want to get included (and of course
you actually contributed something)

.. _README:
   https://github.com/pymzml/pymzML/blob/master/README.rst

Commit messages
***************

First of all, please be concise and as descriptive (explicit is better than
implicit :) ) as possible. It is always
helpful to point out, which parts of pymzML were changed/fixed (e.g.
documentation or example scripts etc. ). In the same time, please avoid
unneccesarily long messages.
If possible, always use a headline in your commit message and list all changes as bullet points.


Code standards and conventions
******************************

Since this a collaborative project, you will encounter different coding styles.
Despite the fact that we know that diversity is beautiful, we need to keep some
common line on how to code (This list may be further extended). We generally use
PEP8 style (https://www.python.org/dev/peps/pep-0008/) with the exception of
E203 (whitespaces before : in order to align values in dicts). Additionally
this list will give you some things to think about:

  | Re-think naming of variables at least twice
  | Re-check deleting of own debug code before sending Pull requests
  | Re-check own files created by nosetests and add it into '.gitignore' before sending Pull requests

---
**NOTE**

In future we might change to using black (https://github.com/python/black) to have one clear standard for code formatting.

---


Test philosophy
***************

Test your code! Seriously, test you code! If you add new functionality or nodes
at the same time provide (a) test function(s). We have already a set of tests
and different files, which can be used for the test. Avoid adding new test files
if possible to keep the repo small.

Test suite layout
=================

The test suite is being rebuilt (see issue #441). Until that work is done, two
suites run side by side:

* ``tests/legacy/`` holds the previous test suite. It is **frozen**: it keeps
  running until the new suite covers its behaviour, and then it is retired test
  by test. **Do not add new tests to it.** The only edits made to it are path
  fixes needed after moving it there, expected values that follow a
  corrected file in ``tests/data`` (#445), and closing files that Windows could
  not delete otherwise (#447); it still writes into
  ``tests/data``, which new tests must not do.
* New tests go into the other folders under ``tests/`` and are written as plain
  pytest functions (no ``unittest.TestCase`` classes). Give each new folder an
  ``__init__.py`` so its module names can't clash with legacy modules.

  * ``tests/generator/`` writes synthetic mzML files with known contents into a
    temporary directory (``write_mzml(tmp_path, container=..., mzml_index=...)``,
    for the containers plain, gzip, indexed gzip and in-memory bytes, with the
    mzML index present, absent or malformed) and checks its own output against
    the mzML 1.1 schema (``lxml``, a test-only dependency).
    ``gsgr_index="malformed"`` breaks the GSGR index of an indexed gzip file;
    the mzML document in it stays valid.
    ``native_id_format=`` picks one of the native ID formats in
    ``NATIVE_ID_FORMATS`` (Thermo with one or two controllers, WIFF, Bruker
    TDF, Waters, scan number only, ``index=`` for peak lists, and custom). A
    format added there also needs its native IDs in ``expected_native_ids.py``
    and its PSI-MS term in ``schema_test.py``. Deliberately broken files (a
    malformed mzML index, custom native IDs) are labelled
    ``synthetic.schema_valid == False`` and exempt from schema validation.
    ``spectrum_list_count=`` writes a header count that differs from the
    spectra in the file, and ``chromatograms=True`` adds a TIC and an SRM
    chromatogram. ``precision=`` (32 or 64 bits) and ``compression=`` (none or
    zlib) set how the binary arrays are written, and ``peaks=`` the m/z and
    intensity arrays in them. ``line_ending=`` writes LF or CRLF line endings.
    Open the result with ``Reader(synthetic.source())``, which is the path or,
    for bytes, a new ``io.BytesIO``. Prefer a generated file to a new file in
    ``tests/data``.
  * ``tests/journeys/`` reads those files through the public API (``Reader``,
    ``Spectrum``, ``Chromatogram``). Every access asserts that the returned
    spectrum has the native ID that was asked for. Each journey test carries
    exactly one of the markers ``contract`` or ``characterisation``; a test
    with neither or both stops the run. The file variants and the handling of
    known failures are shared by the journey modules, in ``variants.py``.
    ``gsgr_round_trip_test.py`` reads files that pymzML's own writer
    (``index_gzip``) converted, instead of the generator's indexed gzip files.
    It marks its known failures itself, with the exception each one raises,
    because they depend on the file converted and not on the variants.
  * ``tests/unit/`` checks decoding and metadata against independent sources
    of truth: the MS-Numpress reference vectors, and what OpenMS reads from the
    files in ``tests/data``.
  * ``tests/installed_package/`` checks what the installed wheel contains (see
    `Installed-package check`_).
  * ``tests/expected/`` holds OpenMS's reading of those files, written by
    ``scripts/generate_expected.py`` and committed, so OpenMS never runs in CI.
    Never edit these files by hand; regenerate them (see the README there).
    Where OpenMS and pymzML disagree, a maintainer decides which is right and
    records the decision in ``tests/unit/openms_expected_test.py``, never in the
    generated files.

Run the whole suite from any directory with ``pytest`` (or ``pytest path/to/pymzML``).

Markers
=======

Markers are registered and described in ``tests/conftest.py`` (``pytest
--markers`` lists them); unknown markers are an error. In short:

* ``contract``: behaviour pymzML commits to keep, also in v3.
* ``characterisation``: records what pymzML does today; v3 may change it on purpose.
* ``full_matrix``: the full file-variant grid for tests that run on one
  representative variant on PRs. Access journeys always run on the full grid.
* ``corpus``: runs against the reference corpus of real-world files (nightly runs).
* ``bench``: speed benchmark (release and manual runs only).
* ``known_failures({variant: "#issue"})``: a journey fails on these file
  variants because of a known bug. The journeys turn each entry into
  ``xfail(strict=True, reason="#issue")``, so a fix makes the run fail until
  the entry is removed. Every entry needs a GitHub issue. Keyword arguments
  restrict the entries to some parameter values, e.g.
  ``known_failures({...}, position=(2, 4))`` when the first spectrum
  is still found; a test can carry several of these markers.

Select or exclude them with ``-m``, e.g. ``pytest -m "not corpus and not bench"``.

Benchmarks
==========

``pytest`` excludes the ``bench`` marker by default. Run the report-only
benchmarks on demand with ``tox -e benchmarks`` (or, with pytest-benchmark
installed, ``pytest -m bench --benchmark-group-by=func tests/benchmarks``).
The separate Benchmarks workflow runs this command for version tags and
manual dispatches on Linux, Windows and macOS; it does not run on pull
requests or nightly and is independent of package publication. Timings
appear in its test logs, with no timing thresholds or comparisons against
previous runs.

The benchmarks use the same five-spectrum synthetic file, with a valid mzML
index and Thermo scan numbers, in each container. Fixture creation is not
measured. Each timed operation opens and closes a fresh reader. Iteration
reads every spectrum's native ID and random access reads the IDs of three
non-monotonic scan numbers. These measure end-to-end small-file access with
warm filesystem caches, not peak-array decoding, cold-disk or large-file
performance. In-memory bytes are strict expected failures because of #487
and contribute no successful timings until that Reader bug is fixed.

Optional dependencies
=====================

Tests must run with and without the optional dependencies (``pynumpress``,
``plotly``, ``ms_deisotope``). A test module that needs one imports it with
``pytest.importorskip("<name>")`` at module level, never with a plain top-level
import, so a missing dependency skips that module instead of aborting the run.
The one exception is a module whose cases are parametrised over files and only
some files need the dependency (``tests/unit/openms_expected_test.py``): it
marks those cases with ``pytest.mark.skipif`` on
``importlib.util.find_spec("<name>") is None`` and skips nothing else.
CI runs the suite on Ubuntu, Windows and macOS, each time with the optional
dependencies and without them (``tox -e minimal``). "With" means all of them on
Ubuntu (``tox -e py``), and all but ``ms_deisotope`` on Windows and macOS (``tox -e
no_deconvolution``), because it has no wheels and its source build fails on macOS
(#467).

Installed-package check
=======================

CI also builds the wheel the way a release does and runs the journeys against it,
in a clean environment with only the declared dependencies and ``pytest``. The
tests in ``tests/installed_package/`` check that the journeys import that wheel,
that it holds every module and OBO file, and that it holds no test data or stray
files. They are skipped without ``--installed-package``. To run the check
locally (needs `uv <https://docs.astral.sh/uv/>`_ and an empty ``dist`` folder)::

    uv build
    uv run --isolated --no-project --no-build --with dist/*.whl --with pytest \
        pytest --installed-package tests/installed_package tests/journeys

A new kind of data file in the package must be added to ``is_expected`` in
``contents_test.py``.

Review checklist for tests
==========================

A test that cannot fail must never be merged. Reviewers check every new test for:

* At least one assertion that can actually fail. No tests without assertions,
  no ``assertIsNotNone`` on values that can never be ``None``, no
  ``assertIsNotNone(len(x))``.
* Specific exceptions only. No ``assertRaises(Exception)`` or
  ``pytest.raises(Exception)``; assert the exception type the API defines.
* Expected values from an independent source (a specification, a reference
  tool, a documented worked example), never computed the same way the code
  computes them.
* Ordered data compared in order (no ``assertCountEqual`` on m/z or intensity arrays).
* One case per test; use parametrisation for tables of cases.
* No test that decides at runtime, based on its data, whether to run
  (no ``skipTest`` because a file happens to lack spectra, no ``try/except``
  that turns a crash into a skip).
* Only the public API (``Reader``, ``Spectrum``, ``Chromatogram``), no private
  methods or attributes. The agreed exceptions: MS-Numpress codec tests against
  the reference vectors, the check of the bundled OBO files, the file list of the
  installed wheel in ``tests/installed_package/``, ``index_gzip`` to
  write the files for the GSGR round trip, and the test suite's own synthetic file generator. Tests read the full native ID from
  ``element.get("id")`` of a ``Spectrum`` or ``Chromatogram``, because neither
  has an accessor for it (``Spectrum.ID`` is only the scan number).
* Writes only to temporary directories (``tmp_path``), never into the source tree.
* No timing assertions; speed belongs in ``bench`` tests.
* The author has seen the test fail before it passed, and the pull request says
  how (a broken input, a reverted fix, or a strict ``xfail``).


Sphinx guide
************

We use Sphinx to automatically build and format the documentation. Please keep
this style in your docstrings


Other rules and cosiderations
*****************************

Please focus on contributing mainly source code and refrain from adding large files (e.g. obo files).
For such files, please contact the pymzML team so they can be committed by our labbot, which allows us
to keep the overview of code contributions neat and clean.

Merge/pull requests
*******************

Please use the pull request to push your code to the master repository. It will
be automatically tested by GitHub Actions on Linux, Windows and macOS. Pull
requests will be discussed by the main dev team and merged into pymzML.


Issues
******

If you have an issue or problem, please first search all open issues and pull
request to avoid duplication of efforts. If you have a fix for the problem you
may directly open a pull requets. On the other hand, if you plan to or
are already working on implementing new stuff, you may also open an issue and
(pre-) announce your contribution. Please tag then the issue with
'enhancement'. In general the core team of pymzML will also take care of crucial
bugs in the main code. Since pymzML is open source, we cannot maintain every detail
and assure its compatibility and functionality (please be reminded here to test
your code, seriously, test your code)


Citation
********

Be reminded, that in an academic world, citations are the only credit that one can hope for ;)
If you use pymzML, do not forget to cite us

*M Kösters, J Leufken, S Schulze, K Sugimoto, J Klein, R P Zahedi, M Hippler, S A Leidel, C Fufezan; pymzML v2.0: introducing a highly compressed and seekable gzip format, Bioinformatics, doi: https://doi.org/10.1093/bioinformatics/bty046*

.. _publicationtitle: https://doi.org/10.1093/bioinformatics/bty046
.. |publicationtitle| replace:: *pymzML v2.0: introducing a highly compressed and seekable gzip format*
