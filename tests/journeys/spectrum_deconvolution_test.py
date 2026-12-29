"""Deconvolution maths checked against worked isotopic envelopes (issues #441, #454).

Skips cleanly when the optional dependency ``ms_deisotope`` is not installed.
Expected neutral monoisotopic masses are derived analytically from
M = z * (m/z - m_p) with proton mass m_p = 1.007276466621 Da (CODATA 2022)
and C13-C12 neutron-mass spacing delta_m = 1.003354835 Da (IUPAC 2021).
"""

from __future__ import annotations

import pytest

pytest.importorskip("ms_deisotope")


@pytest.mark.contract
@pytest.mark.parametrize(
    (
        "mzs",
        "intensities",
        "expected_neutral_mass",
        "expected_intensity",
        "expected_charge",
    ),
    [
        # Charge z = +2 synthetic peptide, neutral monoisotopic mass M = 1000.0 Da:
        #   m/z(M0) = (1000.0 + 2 * 1.007276466621) / 2 = 501.007276466621
        #   m/z(M1) = m/z(M0) + 1.003354835 / 2 = 501.508953884121
        #   m/z(M2) = m/z(M0) + 1.003354835     = 502.010631301621
        # Summed envelope intensity = 100 + 54 + 16 = 170.0
        (
            [501.007276466621, 501.508953884121, 502.010631301621],
            [100.0, 54.0, 16.0],
            1000.0,
            170.0,
            2,
        ),
        # Charge z = +3 synthetic peptide, neutral monoisotopic mass M = 1500.0 Da:
        #   m/z(M0) = (1500.0 + 3 * 1.007276466621) / 3 = 501.007276466621
        #   m/z(M1) = m/z(M0) + 1.003354835 / 3 = 501.341728078288
        #   m/z(M2) = m/z(M0) + 2 * 1.003354835 / 3 = 501.676179689954
        # Summed envelope intensity = 100 + 82 + 35 = 217.0
        (
            [501.007276466621, 501.341728078288, 501.676179689954],
            [100.0, 82.0, 35.0],
            1500.0,
            217.0,
            3,
        ),
    ],
    ids=["charge_2_1000Da", "charge_3_1500Da"],
)
def test_deconvolute_worked_isotopic_envelopes(
    read_synthetic_spectrum,
    mzs,
    intensities,
    expected_neutral_mass,
    expected_intensity,
    expected_charge,
):
    """Spectrum.peaks('deconvoluted') recovers neutral mass, summed intensity, and charge.

    Source: analytical M = z * (m/z - m_p) with m_p = 1.007276466621 Da and
    C13-C12 spacing 1.003354835 Da.
    Tolerance: abs=1e-3 Da on neutral mass (well above proton-mass constant
    differences across libraries while catching any wrong charge or isotope
    assignment); abs=1e-6 on summed envelope intensity.
    """
    spec = read_synthetic_spectrum(mzs, intensities, ms_level=2)
    decon = spec.peaks("deconvoluted")

    assert len(decon) == 1
    assert decon[0][0] == pytest.approx(expected_neutral_mass, abs=1e-3)
    assert decon[0][1] == pytest.approx(expected_intensity, abs=1e-6)
    assert decon[0][2] == expected_charge
