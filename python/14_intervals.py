"""Intervals for every headline number (review of November 28, 2026, TS-3,
TS-4, and TS-6).

Each interval is a game-cluster percentile bootstrap: draw the study's games
with replacement (DRAWS times), recompute the number from the drawn games'
rows, and take the 2.5th and 97.5th percentiles. The game is the resampling
unit because every number here shares within-game dependence: one lead per
game for the join, one pair of teams and one arena per game for spacing and
workload. With 10 games (8 for workload), these intervals are rough; they
show the scale of the uncertainty, not a precise bound.

The eFG% and three-point-share contrasts recompute the spacing quartile cut
points inside every draw, as 06 does on the full data. Four quartiles were
compared and one contrast (widest minus tightest) is reported; it was the
contrast the study's text already described, not one picked after a search.

Inputs : output/player_workload.csv, output/spacing_frames.csv,
         output/possession_validation.csv, output/lead_logo.csv,
         output/baseline_ball_half.csv, output/spacing_at_shot.csv
Output : output/intervals.csv (one row per quantity)
Run:     python python/14_intervals.py
--check: recompute with the same seed and fail if the committed table differs.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"

DRAWS = 4000
SEED = 20261128
MIN_LIVE_MINUTES = 20


def q_nearest(sorted_x: np.ndarray, q: float) -> float:
    """polars' default quantile ("nearest", ties rounded up), which 06 uses
    for the spacing quartile cut points."""
    return float(sorted_x[int(math.floor((len(sorted_x) - 1) * q + 0.5))])


def efg_contrasts(hull: np.ndarray, made: np.ndarray, value: np.ndarray) -> tuple[float, float]:
    """Widest minus tightest quartile: eFG% and three-point-attempt share."""
    s = np.sort(hull)
    c1, c3 = q_nearest(s, 0.25), q_nearest(s, 0.75)
    lo, hi = hull <= c1, hull > c3
    pts = made * np.where(value == 3, 1.5, 1.0)
    efg = pts[hi].mean() - pts[lo].mean()
    share = (value[hi] == 3).mean() - (value[lo] == 3).mean()
    return float(efg), float(share)


def by_game(df: pl.DataFrame, games: list[str], cols: list[str]) -> list[dict]:
    return [{c: df.filter(pl.col("game") == g)[c].to_numpy() for c in cols} for g in games]


def boot(stat, parts: list[dict], rng: np.random.Generator) -> np.ndarray:
    g = len(parts)
    out = np.empty(DRAWS)
    for b in range(DRAWS):
        idx = rng.integers(0, g, g)
        drawn = {k: np.concatenate([parts[i][k] for i in idx]) for k in parts[0]}
        out[b] = stat(drawn)
    return out


def ratio(a: str, n: str):
    return lambda d: d[a].sum() / d[n].sum()


def build() -> pl.DataFrame:
    rng = np.random.default_rng(SEED)
    rows = []

    def add(name: str, unit: str, parts: list[dict], stat, n_units: int) -> None:
        full = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        est = stat(full)
        draws = boot(stat, parts, rng)
        lo, hi = np.quantile(draws, [0.025, 0.975])
        rows.append({"quantity": name, "estimate": float(est), "lo": float(lo),
                     "hi": float(hi), "unit": unit, "n_units": n_units,
                     "draws": DRAWS})

    w = pl.read_csv(OUT / "player_workload.csv").filter(
        pl.col("in_workload") & (pl.col("live_minutes") >= MIN_LIVE_MINUTES))
    gw = sorted(w["game"].unique().to_list())
    add("median_distance_miles", "game", by_game(w, gw, ["dist_miles"]),
        lambda d: np.median(d["dist_miles"]), len(gw))

    s = pl.read_csv(OUT / "spacing_frames.csv")
    gs = sorted(s["game"].unique().to_list())
    add("median_hull_sqft", "game", by_game(s, gs, ["hull_area"]),
        lambda d: np.median(d["hull_area"]), len(gs))

    v = (pl.read_csv(OUT / "possession_validation.csv")
         .join(pl.read_csv(OUT / "lead_logo.csv")
               .select("game", logo_checked="shots_checked", logo_agree="shots_agree"),
               on="game")
         .join(pl.read_csv(OUT / "baseline_ball_half.csv")
               .select("game", base_shots_checked="shots_checked",
                       base_shots_agree="shots_agree", base_to_checked="to_checked",
                       base_to_agree="to_agree"), on="game")
         .sort("game"))
    gv = v["game"].to_list()
    cols = ["fga_agree", "fga_checked", "to_agree", "to_checked", "logo_agree",
            "logo_checked", "base_shots_agree", "base_shots_checked",
            "base_to_agree", "base_to_checked"]
    pv = by_game(v, gv, cols)
    add("shot_agreement_in_sample", "game", pv, ratio("fga_agree", "fga_checked"), len(gv))
    add("shot_agreement_held_out_game", "game", pv, ratio("logo_agree", "logo_checked"), len(gv))
    add("turnover_agreement", "game", pv, ratio("to_agree", "to_checked"), len(gv))
    add("baseline_shot_agreement", "game", pv,
        ratio("base_shots_agree", "base_shots_checked"), len(gv))
    add("baseline_turnover_agreement", "game", pv,
        ratio("base_to_agree", "base_to_checked"), len(gv))
    add("heuristic_minus_baseline_shots", "game", pv,
        lambda d: ratio("fga_agree", "fga_checked")(d)
        - ratio("base_shots_agree", "base_shots_checked")(d), len(gv))
    add("heuristic_minus_baseline_turnovers", "game", pv,
        lambda d: ratio("to_agree", "to_checked")(d)
        - ratio("base_to_agree", "base_to_checked")(d), len(gv))

    sh = pl.read_csv(OUT / "spacing_at_shot.csv").with_columns(
        pl.col("made").cast(pl.Float64))
    gsh = sorted(sh["game"].unique().to_list())
    psh = by_game(sh, gsh, ["hull_area", "made", "shot_value"])
    add("efg_widest_minus_tightest", "game", psh,
        lambda d: efg_contrasts(d["hull_area"], d["made"], d["shot_value"])[0], len(gsh))
    add("share3_widest_minus_tightest", "game", psh,
        lambda d: efg_contrasts(d["hull_area"], d["made"], d["shot_value"])[1], len(gsh))
    return pl.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    check = ap.parse_args().check
    table = build()
    if check:
        same = table.equals(pl.read_csv(OUT / "intervals.csv"))
        print("INTERVALS CHECK", f"PASSED: {table.height} intervals reproduce "
              f"(seed {SEED}, {DRAWS} draws)" if same else
              "FAILED: committed output/intervals.csv differs from a rerun")
        return 0 if same else 1
    table.write_csv(OUT / "intervals.csv")
    with pl.Config(tbl_rows=-1, tbl_cols=-1, tbl_width_chars=140):
        print(table)
    return 0


if __name__ == "__main__":
    sys.exit(main())
