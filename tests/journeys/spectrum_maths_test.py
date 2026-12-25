"""Spectrum maths checked against independent worked examples (issues #441, #454).

Every expected value below is derived analytically from its mathematical
definition (exact Gaussian 3-point fit, Euclidean cosine inner product,
sample mean/median/unscaled MAD, relative mass-error bounds) rather than
recomputed with pymzML. All tests exercise only the public Reader / Spectrum API.
"""

from __future__ import annotations

import numpy as np
import pytest


# ---------------------------------------------------------------------------
# Centroiding: Spectrum.peaks("centroided")
# ---------------------------------------------------------------------------


@pytest.mark.contract
def test_centroid_asymmetric_gaussian_recovers_analytical_mu_and_amplitude(
    read_synthetic_spectrum,
):
    """Three-point Gaussian peak I(x) = A * exp(-(x - mu)^2 / (2 * sigma^2)).

    Source: analytical evaluation for mu = 500.1, A = 1000.0, sigma = 0.5 at
    x in {499.5, 500.0, 500.5}:
      y(499.5) = 1000 * exp(-0.72) = 486.7522559599717
      y(500.0) = 1000 * exp(-0.02) = 980.1986733067553
      y(500.5) = 1000 * exp(-0.32) = 726.1490370736909
    Three non-collinear points on a Gaussian uniquely determine (mu, A, sigma)
    in log space, so exact recovery is (500.1, 1000.0).
    Tolerance: abs=1e-6 covers IEEE-754 float64 log/exp rounding across platforms.
    """
    mzs = [498.5, 499.0, 499.5, 500.0, 500.5, 501.0]
    intensities = [
        0.0,
        0.0,
        486.7522559599717,
        980.1986733067553,
        726.1490370736909,
        0.0,
    ]
    spec = read_synthetic_spectrum(mzs, intensities, profile=True)
    centroided = spec.peaks("centroided")

    assert len(centroided) == 1
    assert centroided[0][0] == pytest.approx(500.1, abs=1e-6)
    assert centroided[0][1] == pytest.approx(1000.0, abs=1e-6)


@pytest.mark.characterisation
def test_centroid_symmetric_gaussian_v2_perturbation_bias(
    read_synthetic_spectrum,
):
    """Symmetric Gaussian I(x) = 1000 * exp(-(x - 500.0)^2 / (2 * 0.5^2)).

    Source: analytical samples at x in {499.5, 500.0, 500.5} have y1 == y3 =
    1000 * exp(-0.5) = 606.5306597126334 and y2 = 1000.0 (true center 500.0).
    Characterises current v2 behaviour where equal shoulders trigger y3 += 0.01 * y1
    to avoid log(y3 / y1) == 0, shifting the fitted peak to ~500.00251 m/z and
    amplitude ~1000.0125. Tolerance: abs=1e-4 around the perturbed analytical fit.
    """
    mzs = [498.5, 499.0, 499.5, 500.0, 500.5, 501.0]
    intensities = [0.0, 0.0, 606.5306597126334, 1000.0, 606.5306597126334, 0.0]
    spec = read_synthetic_spectrum(mzs, intensities, profile=True)
    centroided = spec.peaks("centroided")

    assert len(centroided) == 1
    assert centroided[0][0] == pytest.approx(500.00251258, abs=1e-4)
    assert centroided[0][1] == pytest.approx(1000.01250062, abs=1e-4)


@pytest.mark.contract
def test_centroid_passthrough_for_centroid_spectrum(read_synthetic_spectrum):
    """Centroided mzML spectra (MS:1000127) are returned unchanged by peaks('centroided').

    Source: PSI-MS MS:1000127 declares peaks are already centroided.
    Tolerance: exact float64 round-trip (abs=1e-12).
    """
    mzs = [150.25, 300.5, 450.75]
    intensities = [100.0, 250.0, 50.0]
    spec = read_synthetic_spectrum(mzs, intensities, profile=False)
    peaks = spec.peaks("centroided")

    assert len(peaks) == 3
    np.testing.assert_allclose(peaks[:, 0], mzs, atol=1e-12, rtol=0.0)
    np.testing.assert_allclose(peaks[:, 1], intensities, atol=1e-12, rtol=0.0)


# ---------------------------------------------------------------------------
# Cosine similarity: Spectrum.similarity_to
# ---------------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.parametrize(
    ("mzs_a", "i_a", "mzs_b", "i_b", "expected"),
    [
        # Identical distinct spectra: u . u / (||u|| ||u||) = 25 / 25 = 1
        ([100.0, 200.0], [3.0, 4.0], [100.0, 200.0], [3.0, 4.0], 1.0),
        # Positive scalar invariance (k = 7): (7u . u) / (7||u|| ||u||) = 1
        ([100.0, 200.0], [3.0, 4.0], [100.0, 200.0], [21.0, 28.0], 1.0),
        # Orthogonal spectra (disjoint integer m/z bins): 0 / (5 * 5) = 0
        ([100.0], [5.0], [200.0], [5.0], 0.0),
        # 3-4-5 right triangle: (3*3 + 4*0) / (5 * 3) = 9/15 = 3/5 = 0.6
        ([100.0, 200.0], [3.0, 4.0], [100.0, 200.0], [3.0, 0.0], 0.6),
        # Symmetric acute pair: (3*4 + 4*3) / (5 * 5) = 24/25 = 0.96
        ([100.0, 200.0], [3.0, 4.0], [100.0, 200.0], [4.0, 3.0], 0.96),
    ],
    ids=[
        "identical_distinct",
        "scale_invariant",
        "orthogonal_disjoint",
        "pythagorean_3_5",
        "rational_24_25",
    ],
)
def test_similarity_to_worked_cosine_examples(
    read_synthetic_spectrum, mzs_a, i_a, mzs_b, i_b, expected
):
    """Cosine similarity checked against textbook inner product (u.v)/(||u|| ||v||).

    Source: exact rational inner products on integer-binned vectors.
    Tolerance: abs=1e-12 accounts for float64 sqrt/division rounding only.
    """
    spec_a = read_synthetic_spectrum(mzs_a, i_a)
    spec_b = read_synthetic_spectrum(mzs_b, i_b)

    assert spec_a.similarity_to(spec_b) == pytest.approx(expected, abs=1e-12)
    assert spec_b.similarity_to(spec_a) == pytest.approx(expected, abs=1e-12)


@pytest.mark.characterisation
def test_similarity_to_round_precision_binning(read_synthetic_spectrum):
    """round_precision controls m/z rounding via round(mz, round_precision).

    Source: 100.2 and 100.3 both round to 100 at precision 0 (cosine = 1.0)
    but stay distinct at precision 1 (cosine = 0.0).
    Tolerance: abs=1e-12 (exact 0 and 1).
    """
    spec_a = read_synthetic_spectrum([100.2], [10.0])
    spec_b = read_synthetic_spectrum([100.3], [10.0])

    assert spec_a.similarity_to(spec_b, round_precision=0) == pytest.approx(
        1.0, abs=1e-12
    )
    assert spec_a.similarity_to(spec_b, round_precision=1) == pytest.approx(
        0.0, abs=1e-12
    )


@pytest.mark.contract
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="Empty decoded mzML spectra return NaN instead of 0.0 in similarity_to (#479)",
)
@pytest.mark.parametrize("empty_side", ["left", "right"])
def test_similarity_to_empty_spectrum_is_zero(read_synthetic_spectrum, empty_side):
    """Cosine similarity involving an empty spectrum should return 0.0, not NaN.

    Source: zero-norm guard contract (similarity_to documents return in [0, 1]).
    Tolerance: abs=1e-12.
    """
    non_empty = read_synthetic_spectrum([100.0, 200.0], [3.0, 4.0])
    empty = read_synthetic_spectrum([], [])
    cos = (
        empty.similarity_to(non_empty)
        if empty_side == "left"
        else non_empty.similarity_to(empty)
    )
    assert cos == pytest.approx(0.0, abs=1e-12)


# ---------------------------------------------------------------------------
# Noise estimation and filtering: estimated_noise_level & remove_noise
# ---------------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.parametrize(
    ("intensities", "mode", "expected"),
    [
        # Odd n=5: [10, 20, 20, 30, 120] -> mean = 200/5 = 40; median = 20
        ([10.0, 20.0, 20.0, 30.0, 120.0], "mean", 40.0),
        ([10.0, 20.0, 20.0, 30.0, 120.0], "median", 20.0),
        # Even n=4: [10, 20, 40, 50] -> mean = 120/4 = 30; median = (20+40)/2 = 30
        ([10.0, 20.0, 40.0, 50.0], "mean", 30.0),
        ([10.0, 20.0, 40.0, 50.0], "median", 30.0),
    ],
    ids=["odd_mean", "odd_median", "even_mean", "even_median"],
)
def test_estimated_noise_level_mean_and_median(
    read_synthetic_spectrum, intensities, mode, expected
):
    """Sample mean and median against hand-worked integer datasets.

    Source: standard definitions mean = sum(x)/n, median = middle / mid-pair average.
    Tolerance: abs=1e-12 (exact dyadic floats).
    """
    mzs = [100.0 * (idx + 1) for idx in range(len(intensities))]
    spec = read_synthetic_spectrum(mzs, intensities)

    assert spec.estimated_noise_level(mode=mode) == pytest.approx(expected, abs=1e-12)


@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("intensities", "expected"),
    [
        # |x - 20| sorted = [0, 0, 10, 10, 100] -> unscaled MAD = 10
        ([10.0, 20.0, 20.0, 30.0, 120.0], 10.0),
        # |x - 30| sorted = [10, 10, 20, 20] -> unscaled MAD = 15
        ([10.0, 20.0, 40.0, 50.0], 15.0),
    ],
    ids=["odd_unscaled_mad", "even_unscaled_mad"],
)
def test_estimated_noise_level_unscaled_mad(
    read_synthetic_spectrum, intensities, expected
):
    """estimated_noise_level(mode='mad') computes unscaled median(|x_i - median(x)|).

    Source: unscaled MAD definition (without the 1.4826 normal-consistency factor).
    Marked characterisation because v3 may choose scaled vs unscaled explicitly.
    Tolerance: abs=1e-12 (exact dyadic floats).
    """
    mzs = [100.0 * (idx + 1) for idx in range(len(intensities))]
    spec = read_synthetic_spectrum(mzs, intensities)

    assert spec.estimated_noise_level(mode="mad") == pytest.approx(expected, abs=1e-12)


@pytest.mark.characterisation
def test_estimated_noise_level_empty_spectrum_returns_zero(read_synthetic_spectrum):
    """Current v2 returns 0 for an empty spectrum."""
    spec = read_synthetic_spectrum([], [])
    assert spec.estimated_noise_level(mode="median") == 0


@pytest.mark.contract
def test_remove_noise_keeps_peaks_at_or_above_sn_cutoff(read_synthetic_spectrum):
    """remove_noise retains peaks satisfying intensity / noise_level >= threshold.

    Source: intensities [10, 20, 20, 30, 120] have median = 20.0; at S/N >= 1.5
    the cutoff is 30.0 (inclusive), leaving exactly the peaks at m/z 400 and 500.
    Tolerance: abs=1e-12 (exact input values preserved).
    """
    mzs = [100.0, 200.0, 300.0, 400.0, 500.0]
    intensities = [10.0, 20.0, 20.0, 30.0, 120.0]
    spec = read_synthetic_spectrum(mzs, intensities)

    spec.remove_noise(mode="median", signal_to_noise_threshold=1.5)
    remaining = spec.peaks("centroided")

    np.testing.assert_allclose(remaining[:, 0], [400.0, 500.0], atol=1e-12, rtol=0.0)
    np.testing.assert_allclose(remaining[:, 1], [30.0, 120.0], atol=1e-12, rtol=0.0)


@pytest.mark.contract
def test_remove_noise_explicit_noise_level_override(read_synthetic_spectrum):
    """Explicit noise_level=25.0 and S/N=2.0 sets cutoff 50.0, keeping only 120.0.

    Source: 25.0 * 2.0 = 50.0; only peak (500.0, 120.0) satisfies I >= 50.0.
    Tolerance: abs=1e-12.
    """
    spec = read_synthetic_spectrum([100.0, 200.0, 500.0], [10.0, 49.0, 120.0])
    spec.remove_noise(noise_level=25.0, signal_to_noise_threshold=2.0)
    remaining = spec.peaks("centroided")

    np.testing.assert_allclose(remaining[:, 0], [500.0], atol=1e-12, rtol=0.0)
    np.testing.assert_allclose(remaining[:, 1], [120.0], atol=1e-12, rtol=0.0)


# ---------------------------------------------------------------------------
# Peak lookup: ppm2abs, has_peak, highest_peaks, has_overlapping_peak
# ---------------------------------------------------------------------------


@pytest.mark.characterisation
@pytest.mark.parametrize(
    ("mz", "rel_precision", "direction", "factor", "expected"),
    [
        # 500 + 500 * 1e-5 * 1 * (+1) = 500.005
        (500.0, 1e-5, 1, 1, 500.005),
        # 500 + 500 * 1e-5 * 1 * (-1) = 499.995
        (500.0, 1e-5, -1, 1, 499.995),
        # 500 + 500 * 1e-5 * 2 * (+1) = 500.010
        (500.0, 1e-5, 1, 2, 500.010),
    ],
    ids=["plus_10ppm_fraction", "minus_10ppm_fraction", "plus_2x_10ppm_fraction"],
)
def test_ppm2abs_worked_examples(
    read_synthetic_spectrum, mz, rel_precision, direction, factor, expected
):
    """ppm2abs computes mz + mz * rel_precision * factor * direction.

    Source: relative mass-error bound; marked characterisation because ppm_value
    is passed as a dimensionless fraction (1e-5 for 10 ppm) rather than literal ppm.
    Tolerance: abs=1e-12 (single multiply-add in float64).
    """
    spec = read_synthetic_spectrum([mz], [100.0])
    assert spec.ppm2abs(
        mz, rel_precision, direction=direction, factor=factor
    ) == pytest.approx(expected, abs=1e-12)


@pytest.mark.contract
@pytest.mark.parametrize(
    ("query_mz", "should_match"),
    [
        # Peak at 500.0 with measured_precision = 1e-4 -> half-width 0.05 ([499.95, 500.05])
        (500.0, True),
        (500.03, True),
        (499.97, True),
        (500.10, False),
        (499.90, False),
    ],
    ids=["exact", "inside_upper", "inside_lower", "outside_upper", "outside_lower"],
)
def test_has_peak_within_and_outside_precision(
    read_synthetic_spectrum, query_mz, should_match
):
    """has_peak matches peaks within mz +/- mz * measured_precision.

    Source: at m/z = 500.0 and measured_precision = 1e-4 (100 ppm), the window
    is [499.95, 500.05]; queries sit comfortably inside or outside the boundary.
    Tolerance: abs=1e-12 on returned peak coordinates.
    """
    spec = read_synthetic_spectrum([500.0], [1000.0], measured_precision=1e-4)
    hits = spec.has_peak(query_mz)

    if should_match:
        assert len(hits) == 1
        assert hits[0][0] == pytest.approx(500.0, abs=1e-12)
        assert hits[0][1] == pytest.approx(1000.0, abs=1e-12)
    else:
        assert hits == []


@pytest.mark.characterisation
def test_highest_peaks_returns_top_n_in_ascending_intensity_order(
    read_synthetic_spectrum,
):
    """highest_peaks(2) returns the 2 most intense peaks in ascending intensity order.

    Source: intensities [50, 300, 10, 200] -> top 2 are (400, 200) and (200, 300).
    Marked characterisation because ascending order is a v2 argsort()[-n:] convention.
    Tolerance: abs=1e-12.
    """
    spec = read_synthetic_spectrum(
        [100.0, 200.0, 300.0, 400.0], [50.0, 300.0, 10.0, 200.0]
    )
    top2 = spec.highest_peaks(2)

    assert len(top2) == 2
    np.testing.assert_allclose(top2[:, 0], [400.0, 200.0], atol=1e-12, rtol=0.0)
    np.testing.assert_allclose(top2[:, 1], [200.0, 300.0], atol=1e-12, rtol=0.0)


@pytest.mark.contract
def test_has_overlapping_peak_isolated_and_upper_neighbor(read_synthetic_spectrum):
    """Peaks well inside the tolerance window overlap; isolated peaks do not.

    Source: at measured_precision = 1e-4 (half-width 0.05 at m/z 500), peaks at
    500.0 and 500.02 are 0.02 m/z apart (well inside 0.05), while 300.0 is isolated.
    """
    spec = read_synthetic_spectrum(
        [300.0, 500.0, 500.02], [100.0, 200.0, 150.0], measured_precision=1e-4
    )
    assert spec.has_overlapping_peak(300.0) is False
    assert spec.has_overlapping_peak(500.0) is True


@pytest.mark.contract
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="has_overlapping_peak ignores lower-m/z target and only queries +1 direction (#479)",
)
def test_has_overlapping_peak_detects_lower_mz_neighbor(read_synthetic_spectrum):
    """An overlapping neighbor at lower m/z should also be detected symmetrically.

    Source: at measured_precision = 1e-4 (half-width 0.05 at m/z 500), 499.98
    and 500.0 are 0.02 m/z apart (well inside the 0.05 half-width).
    """
    spec = read_synthetic_spectrum(
        [499.98, 500.0], [150.0, 200.0], measured_precision=1e-4
    )
    assert spec.has_overlapping_peak(500.0) is True
