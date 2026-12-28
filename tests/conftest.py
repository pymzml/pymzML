"""Shared configuration for the pymzML test suite.

The suite is organised in layers (see CONTRIBUTING.rst, "Test suite layout").
This file registers the markers every layer uses and is the source of their
descriptions. Optional dependencies are handled per test module with
``pytest.importorskip``, never with top-level imports (for the one exception see
CONTRIBUTING.rst, "Optional dependencies").
"""

MARKERS = {
    "contract": "behaviour pymzML commits to keep, also in v3",
    "characterisation": "records what pymzML does today; v3 may change it on purpose",
    "full_matrix": (
        "full file-variant grid for tests that run on one representative "
        "variant on PRs (nightly and release runs); access journeys always run "
        "on the full grid and don't use this marker"
    ),
    "corpus": "runs against the reference corpus of real-world files (nightly runs)",
    "bench": "speed benchmark (release and manual runs only)",
    "known_failures(by_variant, **only)": (
        "journey fails on these file variants because of a known bug: maps "
        "variant id to issue (e.g. {'gzip': '#486'}); the journeys' synthetic "
        "fixture turns each into xfail(strict=True) with that reason. Keyword "
        "arguments restrict it to some parameter values (e.g. position=(2, 4))"
    ),
}


def pytest_addoption(parser):
    parser.addoption(
        "--installed-package",
        action="store_true",
        help="check the contents of the installed pymzml wheel; fails when "
        "pymzml is imported from the checkout",
    )


def pytest_configure(config):
    for name, description in MARKERS.items():
        config.addinivalue_line("markers", f"{name}: {description}")
