"""Unit tests for the near-best lead band in python/11_join_diagnostics.py."""
from __future__ import annotations

import polars as pl
import pytest

from conftest import load_script


@pytest.fixture(scope="module")
def jd():
    return load_script("python/11_join_diagnostics.py", "tracking_join_diagnostics")


def _sweep(rates: list[float]) -> pl.DataFrame:
    leads = [i * 0.5 for i in range(len(rates))]
    return pl.DataFrame({"game": ["g"] * len(rates), "lead_s": leads,
                         "shots_checked": [100] * len(rates),
                         "shots_agree": [round(r * 100) for r in rates],
                         "tied_windows": [0] * len(rates), "rate": rates})


def test_band_stops_at_a_dip(jd):
    # best at 1.0 s; 1.5 s dips below the 2-point cut; 2.0 s is near-best
    # again but is not part of the unbroken band around the best lead
    _, bands = jd.lead_summaries(_sweep([0.30, 0.95, 0.96, 0.90, 0.955]))
    row = bands.row(0, named=True)
    assert (row["best_lead_s"], row["band_lo_s"], row["band_hi_s"]) == (1.0, 0.5, 1.0)
    assert row["band_width_s"] == pytest.approx(0.5)


def test_band_spans_an_unbroken_plateau(jd):
    _, bands = jd.lead_summaries(_sweep([0.30, 0.95, 0.96, 0.95, 0.80]))
    row = bands.row(0, named=True)
    assert (row["band_lo_s"], row["band_hi_s"], row["band_width_s"]) == (0.5, 1.5, 1.0)
