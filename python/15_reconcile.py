"""The reconcile gate: the R and Python implementations must agree.

R (R/01_frames.R, R/02_tables.R) and Python (python/03 through 14) each
start from the committed raw inputs (data/moments, data/pbp, data/rosters,
the frozen box score, and the cached league aggregates) and neither reads
the other's tables. This script compares every table both write:

  * counts, labels, chosen leads, and keys must match exactly;
  * every other number must agree within TOL_EXACT, relative to its size
    (sums of many floats differ in the last bits between polars and R);
  * bootstrap interval endpoints come from different random draws in the
    two languages (numpy's generator against R's), so they cannot match
    draw for draw: each endpoint must agree within TOL_INTERVAL of the
    Python interval's width. Their point estimates must agree within
    TOL_EXACT.

Rows are matched on each table's keys; a table whose keys can repeat (two
shots at the same clock) is matched in sorted order instead.

Run: python python/15_reconcile.py     (non-zero exit on any mismatch)
"""
from __future__ import annotations

import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"

TOL_EXACT = 1e-9       # relative: |py - r| <= TOL_EXACT * max(1, |py|)
TOL_INTERVAL = 0.10    # interval endpoints: within this share of the width

# (table, keys, integer or label columns that must match exactly,
#  float columns that must match within TOL_EXACT)
TABLES = [
    ("player_workload.csv", ["game", "player_id"], ["frames", "in_workload", "team_id"],
     ["live_seconds", "dist_ft", "mean_speed", "p95_speed", "max_speed", "dist_miles",
      "live_minutes"]),
    ("spacing_frames.csv", ["game", "period", "game_clock", "team_id"], [], ["hull_area"]),
    ("frame_coverage.csv", ["game", "period"], ["distinct"],
     ["length", "expected", "coverage", "first_clock", "start_gap"]),
    ("frame_counts.csv", ["game"], ["frames", "position_rows", "player_rows", "ball_rows"], []),
    ("lead_sweep.csv", ["game", "lead_s"], ["shots_checked", "shots_agree", "tied_windows"],
     ["rate"]),
    ("possession_validation.csv", ["game"],
     ["calibrated_lead_s", "fga_checked", "fga_agree", "to_checked", "to_agree"],
     ["fga_rate", "to_rate"]),
    ("possession_abstentions.csv", ["game"],
     ["fga_events", "fga_checked", "to_events", "to_checked"], []),
    ("spacing_at_shot.csv", None, ["game", "period", "made", "shot_value"],
     ["secs_left", "hull_area"]),
    ("spacing_efg_quartiles.csv", ["quartile"], ["n"], ["mean_hull", "efg", "share_3pt"]),
    ("spacing_efg_quartiles_naive.csv", ["quartile"], ["n"],
     ["mean_hull", "efg", "share_3pt"]),
    ("lead_pooled.csv", ["lead_s"], ["shots_checked", "shots_agree", "rate_rank"],
     ["games_min_rate", "games_max_rate", "rate"]),
    ("lead_bands.csv", ["game"], ["best_lead_s", "band_lo_s", "band_hi_s"],
     ["same_clock_rate", "best_rate", "band_width_s"]),
    ("lead_logo.csv", ["game"], ["logo_lead_s", "shots_checked", "shots_agree"], ["rate"]),
    ("baseline_ball_half.csv", ["game"],
     ["lead_s", "shots_checked", "shots_agree", "to_checked", "to_agree"], []),
    ("lead_halves.csv", ["game", "half"],
     ["best_lead_s", "shots_checked", "shots_agree", "game_lead_s"], ["rate", "shift_s"]),
    ("example_shot_join.csv", ["kind", "game_clock"],
     ["game", "period", "off_team_id", "shooter_team_id", "other_team_id"],
     ["t_before_stamp", "z", "calibrated_lead_s"]),
    ("example_spacing_frames.csv", None,
     ["example", "game", "period", "offense_team_id", "entity", "team_id", "made"],
     ["game_clock", "stamp_secs", "frame_hull", "window_mean_hull", "x", "y"]),
    ("trackv3_comparison.csv", ["game", "player_id"], ["game_id", "in_workload"],
     ["live_minutes", "off_min", "minute_diff", "minute_ratio", "dist_miles", "off_dist",
      "dist_ratio", "pace_ratio"]),
    ("trackv3_games.csv", ["game"], ["in_workload", "players"],
     ["dist_miles", "off_dist", "live_minutes", "off_min", "dist_ratio", "minute_ratio",
      "pace_median"]),
    ("validation_vs_official.csv", ["metric"], ["status"],
     ["local", "official", "diff", "tolerance"]),
    ("modern_movement_trend.csv", ["season"], ["n_players", "team_games"],
     ["miles_per_team_game", "off_miles_per_team_game", "def_miles_per_team_game",
      "avg_speed_mph_min_weighted"]),
]


def read(name: str) -> pl.DataFrame:
    return pl.read_csv(OUT / name, infer_schema_length=None,
                       schema_overrides={"game_id": pl.String})


def norm(s: pl.Series) -> pl.Series:
    """Labels as text, booleans spelled one way, whole floats as integers."""
    if s.dtype == pl.Boolean:
        return s.cast(pl.String)
    if s.dtype.is_float():
        return s.map_elements(lambda v: None if v is None else (
            str(int(v)) if float(v).is_integer() else repr(v)), return_dtype=pl.String)
    return s.cast(pl.String).str.to_lowercase()


def compare(name: str, keys, exact: list[str], floats: list[str]) -> tuple[bool, str]:
    r_name = name.replace(".csv", "_r.csv")
    if not (OUT / r_name).exists():
        return False, f"missing output/{r_name}; run R/01_frames.R and R/02_tables.R"
    py, r = read(name), read(r_name)
    if py.height != r.height:
        return False, f"rows differ: Python {py.height}, R {r.height}"
    if keys is None:   # positional match after sorting
        order = exact + floats
        py, r = py.sort(order), r.sort(order)
    else:
        for k in keys:
            py = py.with_columns(norm(py[k]).alias(k))
            r = r.with_columns(norm(r[k]).alias(k))
        r = py.select(keys).join(r, on=keys, how="left", nulls_equal=True)
        if r.height != py.height:
            return False, "keys do not match one to one"
    worst = 0.0
    for c in exact:
        a, b = norm(py[c]), norm(r[c])
        bad = ((a != b) | (a.is_null() != b.is_null())).fill_null(True)
        bad = bad & ~(a.is_null() & b.is_null())
        if bad.any():
            i = int(bad.arg_true()[0])
            return False, f"column {c} differs, first at row {i}: {a[i]} vs {b[i]}"
    for c in floats:
        a, b = py[c].cast(pl.Float64), r[c].cast(pl.Float64)
        if not (a.is_null() == b.is_null()).all():
            return False, f"column {c}: missing values differ"
        d = ((a - b).abs() / a.abs().clip(lower_bound=1.0)).drop_nulls()
        if d.len() and d.max() > TOL_EXACT:
            return False, f"column {c}: max relative difference {d.max():.2e}"
        worst = max(worst, float(d.max() or 0.0))
    return True, f"{py.height} rows, max relative difference {worst:.1e}"


def compare_intervals() -> tuple[bool, str]:
    py, r = read("intervals.csv"), read("intervals_r.csv")
    m = py.join(r, on="quantity", how="full", suffix="_r", coalesce=True)
    if m.height != py.height or py.height != r.height:
        return False, "interval quantities differ between the languages"
    msgs, ok = [], True
    for row in m.iter_rows(named=True):
        width = row["hi"] - row["lo"]
        est = abs(row["estimate"] - row["estimate_r"]) / max(1.0, abs(row["estimate"]))
        lo = abs(row["lo"] - row["lo_r"]) / width
        hi = abs(row["hi"] - row["hi_r"]) / width
        if est > TOL_EXACT or lo > TOL_INTERVAL or hi > TOL_INTERVAL \
                or row["unit"] != row["unit_r"] or row["n_units"] != row["n_units_r"]:
            ok = False
            msgs.append(f"{row['quantity']}: estimate diff {est:.1e}, endpoints "
                        f"{lo:.1%} and {hi:.1%} of the width")
    worst = max(max(abs(a - b), abs(c - d)) / (c - a) for a, b, c, d in
                zip(m["lo"], m["lo_r"], m["hi"], m["hi_r"]))
    return ok, ("; ".join(msgs) if msgs else
                f"{m.height} intervals, estimates equal, endpoints within "
                f"{worst:.1%} of the width (tolerance {TOL_INTERVAL:.0%})")


def main() -> int:
    ok_all = True
    for name, keys, exact, floats in TABLES:
        ok, msg = compare(name, keys, exact, floats)
        ok_all &= ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {msg}")
    ok, msg = compare_intervals()
    ok_all &= ok
    print(f"{'PASS' if ok else 'FAIL'}  intervals.csv: {msg}")
    n = len(TABLES) + 1
    print(f"R/PYTHON RECONCILE {'PASSED' if ok_all else 'FAILED'}: {n} tables "
          f"(exact to {TOL_EXACT:g} relative; interval endpoints within "
          f"{TOL_INTERVAL:.0%} of the width)")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
