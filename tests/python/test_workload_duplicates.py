"""What skipped de-duplication would and would not change.

The raw SportVU archive repeats instants across overlapping event windows.
player_workload() takes each step's time from the game clock, so an exact
repeat of a frame gets dt = 0 and drops out. These tests pin that down on a
real committed game: stacking its frames three times leaves distance, live
minutes, and speeds unchanged, while the row count (what frame-count timing
would use) triples. The README's validation section cites this file.
"""
from __future__ import annotations

import polars as pl
import pytest

from conftest import REPO

GAME = "01.02.2016.DEN.at.GSW"


@pytest.fixture(scope="module")
def game():
    mom = pl.read_parquet(REPO / "data" / "moments" / f"{GAME}.parquet")
    roster = pl.read_parquet(REPO / "data" / "rosters" / f"{GAME}.parquet")
    return mom, roster


def test_exact_repeats_leave_clock_timed_workload_unchanged(tracking, game):
    mom, roster = game
    once = tracking.player_workload(mom, roster).sort("player_id")
    thrice = tracking.player_workload(pl.concat([mom, mom, mom]), roster).sort("player_id")
    for col in ("dist_miles", "live_minutes", "mean_speed", "p95_speed", "frames"):
        assert thrice[col].to_list() == pytest.approx(once[col].to_list(), abs=1e-12), col


def test_exact_repeats_triple_the_row_count(game):
    mom, _ = game
    players = mom.filter(pl.col("entity") == "player")
    stacked = pl.concat([players] * 3)
    assert stacked.height == 3 * players.height
    assert stacked.unique(subset=["period", "game_clock", "player_id"]).height == players.height
