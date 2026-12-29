"""Single smoke test for pymzml.plot.Factory (issues #441, #454).

Plotting is proposed for removal in v3, so coverage is intentionally limited to
one end-to-end smoke test that skips cleanly when plotly is not installed.
Factory.save uses plotly.io.write_html (no browser auto-open).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("plotly")

from pymzml.plot import Factory


@pytest.mark.characterisation
def test_plotting_factory_saves_html_smoke(read_synthetic_spectrum, tmp_path: Path):
    """Rendering a centroid spectrum with Factory.save writes an HTML file with the trace data."""
    spec = read_synthetic_spectrum([150.25, 300.5, 450.75], [100.0, 250.0, 50.0])
    out_file = tmp_path / "spectrum_smoke.html"

    factory = Factory()
    factory.new_plot(title="smoke_title")
    factory.add(
        spec.peaks("centroided"),
        color=(0, 0, 0),
        style="sticks",
        name="smoke_peaks",
    )
    factory.save(filename=str(out_file))

    assert out_file.is_file()
    html = out_file.read_text(encoding="utf-8")
    assert "smoke_title" in html
    assert "smoke_peaks" in html
    assert "300.5" in html
