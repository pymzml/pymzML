"""Report-only timings for reading the same small mzML in each container.

The synthetic fixture is generated outside the timed calls. Each timed call
opens a fresh Reader, reads either every spectrum or three scan numbers in
non-monotonic order, and closes the reader. These are warm-filesystem,
end-to-end measurements, not timings of a cached Reader or large files.
"""

import pytest

from generator.expected_native_ids import NATIVE_IDS
from generator.mzml import CONTAINERS, write_mzml
from journeys.variants import native_id, open_reader

pytest.importorskip("pytest_benchmark")
pytestmark = pytest.mark.bench


def _containers(bytes_error):
    # The journey tests track these in-memory Reader bugs as #487.  Keep the
    # cases visible, but don't report the time taken to fail as throughput.
    return [
        pytest.param(
            container,
            marks=pytest.mark.xfail(strict=True, reason="#487", raises=bytes_error),
        )
        if container == "bytes"
        else container
        for container in CONTAINERS
    ]


@pytest.mark.parametrize("container", _containers(ValueError))
def test_iteration(benchmark, tmp_path, container):
    synthetic = write_mzml(tmp_path, container=container)

    def read_all():
        with open_reader(synthetic) as reader:
            return [native_id(spectrum) for spectrum in reader]

    assert benchmark(read_all) == NATIVE_IDS["thermo"]


@pytest.mark.parametrize("container", _containers(AttributeError))
def test_random_access(benchmark, tmp_path, container):
    synthetic = write_mzml(tmp_path, container=container)
    scan_numbers = (5, 1, 3)

    def read_selected():
        with open_reader(synthetic) as reader:
            return [native_id(reader[scan]) for scan in scan_numbers]

    assert benchmark(read_selected) == [
        NATIVE_IDS["thermo"][scan - 1] for scan in scan_numbers
    ]
