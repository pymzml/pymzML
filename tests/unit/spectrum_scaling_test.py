"""Scaling a spectrum gives the same peaks before and after they were read."""

import os

import numpy as np
import pytest

from pymzml.run import Reader

pytestmark = pytest.mark.contract

EXAMPLE = os.path.join(
    os.path.dirname(__file__), os.pardir, "data", "example.mzML.idx.gz"
)

scalings = pytest.mark.parametrize(
    ("scale", "factor"),
    [(lambda spec: spec * 2, 2), (lambda spec: spec / 4, 0.25)],
    ids=["multiply", "divide"],
)


def fresh_spectrum():
    return Reader(EXAMPLE)[6]


def spectrum_with_read_peaks():
    spec = fresh_spectrum()
    spec.peaks("raw")
    spec.peaks("centroided")
    spec.highest_peaks(3)
    return spec


@scalings
@pytest.mark.parametrize("load", [fresh_spectrum, spectrum_with_read_peaks])
def test_scaling_changes_all_intensities(load, scale, factor):
    expected = fresh_spectrum().peaks("raw") * [1, factor]
    spec = load()
    scale(spec)
    np.testing.assert_allclose(spec.peaks("raw"), expected)
    np.testing.assert_allclose(spec.peaks("centroided"), expected)
    np.testing.assert_allclose(spec.i, expected[:, 1])


@scalings
def test_scaling_changes_highest_peaks(scale, factor):
    expected = np.sort(fresh_spectrum().i)[-3:] * factor
    spec = spectrum_with_read_peaks()
    scale(spec)
    np.testing.assert_allclose(spec.highest_peaks(3)[:, 1], expected)


@scalings
def test_scaling_keeps_the_returned_array(scale, factor):
    spec = fresh_spectrum()
    raw = spec.peaks("raw")
    original = raw.copy()
    scale(spec)
    np.testing.assert_array_equal(raw, original)


def test_scaling_keeps_an_assigned_mz_array():
    original = fresh_spectrum()
    spec = fresh_spectrum()
    spec.mz = original.mz * 1.001
    spec / 2
    np.testing.assert_allclose(spec.mz, original.mz * 1.001)
    np.testing.assert_allclose(spec.i, original.i / 2)
