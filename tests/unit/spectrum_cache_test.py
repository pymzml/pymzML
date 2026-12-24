"""Values derived from the peaks must follow changes to the peaks."""

import numpy as np
import pytest

from pymzml.spec import Spectrum

pytestmark = pytest.mark.contract


def spectrum(peaks):
    spec = Spectrum()
    spec.set_peaks(np.array(peaks, dtype=float), "raw")
    return spec


def denoised_spectrum():
    """Query all derived values, then remove the peaks below 500."""
    spec = spectrum([(100, 1), (200, 1000), (300, 2), (400, 900)])
    spec.has_peak(100)
    spec.highest_peaks(4)
    spec.transformed_peaks
    spec.t_mz_set
    spec.remove_noise(noise_level=500)
    return spec


def test_has_peak_after_remove_noise():
    assert denoised_spectrum().has_peak(100) == []


def test_highest_peaks_after_remove_noise():
    np.testing.assert_array_equal(
        denoised_spectrum().highest_peaks(4), [(400, 900), (200, 1000)]
    )


def test_transformed_values_after_remove_noise():
    spec = denoised_spectrum()
    expected = [(spec.transform_mz(200), 1000), (spec.transform_mz(400), 900)]
    assert spec.transformed_peaks == expected
    assert spec.transform_mz(100) not in spec.t_mz_set


def test_mz_and_i_after_remove_noise():
    spec = denoised_spectrum()
    np.testing.assert_array_equal(spec.mz, [200, 400])
    np.testing.assert_array_equal(spec.i, [1000, 900])


def test_centroided_peaks_after_second_addition():
    total = spectrum([(500, 1)])
    total += spectrum([(500, 1)])
    total.highest_peaks(1)
    total += spectrum([(500, 1)])
    assert total.highest_peaks(1)[0, 1] == pytest.approx(3, rel=1e-3)
    assert total.peaks("centroided")[0, 1] == pytest.approx(3, rel=1e-3)
