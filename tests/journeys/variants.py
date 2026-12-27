"""File variants shared by the journey tests, and their known failures.

A journey that fails on some variants because of a known bug lists them with
``@pytest.mark.known_failures({variant: "#issue"})``; the ``synthetic``
fixture of its module calls :func:`write_variant`, which marks the test
``xfail(strict=True)`` on those variants, so a fix turns the run red until the
entry is removed. Keyword arguments restrict an entry to some parameter values,
e.g. ``position=(2, 4)``; a test can carry several such markers.

pymzML has no accessor for the full native ID (``Spectrum.ID`` is only the
scan number), so :func:`native_id` reads the ``id`` attribute of the
``element`` a ``Spectrum`` or ``Chromatogram`` is constructed from.
"""

from typing import NamedTuple

import pytest

import pymzml
from generator.expected_native_ids import NATIVE_IDS
from generator.mzml import (
    GSGR_INDEX_STATES,
    LINE_ENDINGS,
    MZML_INDEX_STATES,
    write_mzml,
)


def native_id(item):
    """The full native ID: the ``id`` attribute of the item's element."""
    return item.element.get("id")


# Container variant id -> (container, single_line).
CONTAINER_VARIANTS = {
    "plain": ("plain", False),
    "gzip": ("gzip", False),
    "indexed_gzip": ("indexed_gzip", False),
    "bytes": ("bytes", False),
    "bytes_single_line": ("bytes", True),
}


class Variant(NamedTuple):
    container: str
    single_line: bool
    mzml_index: str
    native_id_format: str
    gsgr_index: str
    line_ending: str


def _gsgr_index_states(container):
    """Only indexed gzip files have a GSGR index that can be malformed."""
    return GSGR_INDEX_STATES if container == "indexed_gzip" else ("valid",)


def _line_endings(single_line):
    """A single-line document has no line endings to vary."""
    return ("lf",) if single_line else tuple(LINE_ENDINGS)


# Variant id -> variant. A file with an mzML index, a valid GSGR index, Thermo
# native IDs from one controller and LF line endings keeps the container's id; the
# others add a suffix for each difference, e.g. "gzip-index_absent-wiff",
# "indexed_gzip-gsgr_malformed" or "plain-crlf".
VARIANTS = {
    container_id
    + ("" if gsgr_index == "valid" else f"-gsgr_{gsgr_index}")
    + ("" if mzml_index == "present" else f"-index_{mzml_index}")
    + ("" if native_id_format == "thermo" else f"-{native_id_format}")
    + ("" if line_ending == "lf" else f"-{line_ending}"): Variant(
        container, single_line, mzml_index, native_id_format, gsgr_index, line_ending
    )
    for native_id_format in NATIVE_IDS
    for mzml_index in MZML_INDEX_STATES
    for container_id, (container, single_line) in CONTAINER_VARIANTS.items()
    for gsgr_index in _gsgr_index_states(container)
    for line_ending in _line_endings(single_line)
}
# Every container, index state and line ending, for journeys the native ID format
# doesn't matter to.
THERMO_VARIANTS = [
    variant_id
    for variant_id, variant in VARIANTS.items()
    if variant.native_id_format == "thermo"
]


def open_reader(synthetic, source=None, **kwargs):
    """Open ``synthetic`` as a user would.

    Without an mzML index the user asks for a built offset table
    (``build_index_from_scratch=True``). A malformed index looks like any
    other, so that file is opened with the default arguments, and so is one with a
    malformed GSGR index. Pass ``source`` to keep hold of what is opened (default:
    ``synthetic.source()``); ``kwargs`` are passed on to ``Reader``.
    """
    return pymzml.run.Reader(
        synthetic.source() if source is None else source,
        build_index_from_scratch=synthetic.mzml_index == "absent",
        **kwargs,
    )


def _bytes_issue(variant):
    """Why journeys fail on in-memory bytes.

    Without an mzML index, bytes opened with build_index_from_scratch=True
    fail on the first read (#491). With CRLF line endings that hides another
    bug: the text stream turns CRLF into LF, so the lengths counted in bytes are
    too long, and access through the built offset table would raise ParseError.
    Single-line bytes fail as soon as the reader opens them (#370), before any
    of the other bugs is reached.
    """
    if variant.mzml_index == "absent":
        return "#491"
    return "#370" if variant.single_line else "#487"


BYTES_FAILURES = {
    variant_id: _bytes_issue(variant)
    for variant_id, variant in VARIANTS.items()
    if variant.container == "bytes"
}
# The variants in which the reader can't even be opened. #487 comes later: when
# iteration ends, or a spectrum or chromatogram other than the TIC is accessed.
BYTES_OPENING_FAILURES = {
    variant_id: issue for variant_id, issue in BYTES_FAILURES.items() if issue != "#487"
}
# Access through a malformed GSGR index returns the first spectrum or fails to
# decompress (#505). Iteration doesn't use the index.
GSGR_INDEX_FAILURES = {
    variant_id: "#505"
    for variant_id, variant in VARIANTS.items()
    if variant.gsgr_index == "malformed"
}


def _known_failure(node, variant):
    """The issue a ``known_failures`` marker names for this test, or None."""
    params = getattr(node, "callspec", None)
    params = params.params if params else {}
    for marker in node.iter_markers("known_failures"):
        (by_variant,) = marker.args
        assert set(by_variant) <= set(VARIANTS), f"unknown variant in {by_variant}"
        assert set(marker.kwargs) <= set(params), f"unknown parameter in {marker}"
        if variant in by_variant and all(
            params[name] in values for name, values in marker.kwargs.items()
        ):
            return by_variant[variant]
    return None


def write_variant(request, tmp_path, **kwargs):
    """The file for the variant in ``request.param``, for a ``synthetic`` fixture.

    Marks the test as a strict xfail if a ``known_failures`` marker lists the
    variant. ``kwargs`` are passed on to :func:`generator.mzml.write_mzml`.
    """
    issue = _known_failure(request.node, request.param)
    if issue is not None:
        request.applymarker(pytest.mark.xfail(strict=True, reason=issue))
    return write_mzml(tmp_path, **VARIANTS[request.param]._asdict(), **kwargs)
