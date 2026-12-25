"""Every journey test is marked either ``contract`` or ``characterisation``.

A journey test with neither marker, or with both, stops the run at collection
time, so the classification can't be forgotten (see CONTRIBUTING.rst,
"Markers").
"""

from pathlib import Path

import pytest

JOURNEYS = Path(__file__).parent
CLASSIFICATIONS = ("contract", "characterisation")


def pytest_collection_modifyitems(config, items):
    unclassified = [
        item.nodeid
        for item in items
        if item.path.is_relative_to(JOURNEYS)
        and sum(item.get_closest_marker(name) is not None for name in CLASSIFICATIONS)
        != 1
    ]
    if unclassified:
        raise pytest.UsageError(
            "journey tests need exactly one of the markers "
            f"{' or '.join(CLASSIFICATIONS)}: {', '.join(unclassified)}"
        )
