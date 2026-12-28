"""Configuration for the frozen legacy test suite.

The modules in this folder are the test suite from before issue #441, kept
running until the new suite covers their behaviour. Do not add tests here.
The only edits made when moving them here repoint their data and OBO paths
(one folder deeper); their tests and assertions are unchanged. Since then,
``numpress_spectrum_test.py`` closes its readers, because Windows can't delete a
file that is still open (#447).

Some legacy tests need an optional dependency but import it unguarded or fail
at runtime without it. Instead of editing them, they are reported as skipped
when the dependency is missing, so a minimal install can still run the whole
suite. (``ms2_spec_test.py`` needs ``ms_deisotope`` but already skips itself.)
"""

import importlib.util

import pytest

# Modules that import an optional dependency at module level: skipped whole.
MODULE_NEEDS = {
    "main_ms_numpress_ext_test.py": "pynumpress",
}

# Modules that import fine but where some tests need an optional dependency.
TESTS_NEED = {
    "plot_spec_test.py": ("plotly", {"test_add_plots", "test_save_plot"}),
}


def _missing(dependency):
    return importlib.util.find_spec(dependency) is None


def _reason(module_name, dependency):
    return f"{module_name}: optional dependency {dependency!r} is not installed"


class _SkippedModule(pytest.Module):
    """A test module that is reported as skipped instead of being imported."""

    def __init__(self, *args, reason, **kwargs):
        super().__init__(*args, **kwargs)
        self.skip_reason = reason

    def collect(self):
        pytest.skip(self.skip_reason, allow_module_level=True)


def pytest_pycollect_makemodule(module_path, parent):
    dependency = MODULE_NEEDS.get(module_path.name)
    if dependency is None or not _missing(dependency):
        return None
    return _SkippedModule.from_parent(
        parent, path=module_path, reason=_reason(module_path.name, dependency)
    )


def pytest_collection_modifyitems(items):
    for item in items:
        module_name = item.path.name
        if module_name not in TESTS_NEED:
            continue
        dependency, test_names = TESTS_NEED[module_name]
        if item.originalname in test_names and _missing(dependency):
            reason = _reason(module_name, dependency)
            item.add_marker(pytest.mark.skip(reason=reason))
