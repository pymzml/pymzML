"""The chromatograms a file written with ``chromatograms=True`` must hold.

Written out by hand and not used by the generator, so that the generator tests
and the chromatogram journeys don't share its assumptions. In file order, by ID.
"""

from typing import NamedTuple


class ExpectedChromatogram(NamedTuple):
    type_accession: str
    time: list[float]
    intensity: list[float]


CHROMATOGRAMS = {
    # MS:1000235: total ion current chromatogram
    "TIC": ExpectedChromatogram(
        type_accession="MS:1000235",
        time=[0.5, 1.0, 1.5, 2.0, 2.5],
        intensity=[35.0, 65.0, 95.0, 125.0, 155.0],
    ),
    # MS:1001473: selected reaction monitoring chromatogram
    "SRM SIC 500.25,200.5": ExpectedChromatogram(
        type_accession="MS:1001473",
        time=[0.25, 0.75, 1.25],
        intensity=[7.0, 70.0, 14.0],
    ),
}
