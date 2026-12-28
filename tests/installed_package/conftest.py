"""Skip the installed-package check unless ``--installed-package`` is given.

In a development environment pymzml usually runs from the checkout, so there is
no installed wheel to check.
"""

from pathlib import Path

import pytest

HERE = Path(__file__).parent


def pytest_collection_modifyitems(config, items):
    if config.getoption("--installed-package"):
        return
    skip = pytest.mark.skip(reason="needs an installed wheel (--installed-package)")
    for item in items:
        if item.path.is_relative_to(HERE):
            item.add_marker(skip)
