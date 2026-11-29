"""What the possession-label agreement does and does not show (review of
November 28, 2026, findings TS-3, TS-4, and TS-8).

06_possession_join.py chooses each game's lead to maximize shot agreement and
then reports shot agreement at that lead, so its shot figure is the
in-sample tuning metric. This script commits four tables that put it in
context, each read by 08_findings.py and 14_intervals.py:

  output/lead_logo.csv
      leave-one-game-out shot agreement: for each game, the lead that
      maximizes pooled shot agreement on the OTHER nine games (from
      output/lead_sweep.csv; ties go to the smaller lead, as in 06), and the
      held-out game's shot agreement at that lead. No game's own shots pick
      its own lead.
  output/possession_abstentions.csv
      per game, the field-goal attempts and turnovers in the play-by-play
      (team id not 0) and how many of them the window labeled. 06 leaves an
      event out when its window holds fewer than MIN_FRAMES labeled frames
      or splits evenly between the teams.
  output/baseline_ball_half.csv
      a trivial rule with no nearest-player logic, scored with 06's windows
      and calibrated leads: each frame goes to the team attacking the half
      of the court the ball is in. The side each team attacks in a period
      is one bit per period, read from the ball's mean x in the calibrated
      windows of that period's shots (the home team attacks x > 47 when the
      median of s * (mean x - 47) over the period's shots is above 0, s = +1
      for a home shot and -1 for a visitor shot). That bit uses the shot
      labels, a small advantage to the baseline.
  output/lead_halves.csv
      the lead calibrated separately in each half of each game (periods 1
      and 2; periods 3 and later), with shot agreement at that half's best
      lead, beside the whole-game lead.

Inputs : data/moments/*.parquet, data/pbp/*.parquet, data/rosters/*.parquet,
         output/lead_sweep.csv, output/possession_validation.csv
Run:     python python/13_validation_extras.py           (about two minutes)
--check: rebuild lead_logo.csv from lead_sweep.csv, and check that the
         abstention table's labeled counts equal 06's checked counts, without
         recomputing from frames.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
MOM_DIR = ROOT / "data" / "moments"
PBP_DIR = ROOT / "data" / "pbp"
ROSTER_DIR = ROOT / "data" / "rosters"

_spec = importlib.util.spec_from_file_location(
    "possession_join", Path(__file__).with_name("06_possession_join.py"))
j = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(j)
a3 = j._a3

HALF_COURT_X = 47.0   # ft; the midcourt line on a 94 ft court


def best_lead(sw: pl.DataFrame) -> float:
    """The lead with the highest pooled rate; the smaller lead on a tie."""
    pooled = (sw.group_by("lead_s")
              .agg(pl.col("shots_agree").sum(), pl.col("shots_checked").sum())
              .with_columns(rate=pl.col("shots_agree") / pl.col("shots_checked"))
              .sort(["rate", "lead_s"], descending=[True, False]))
    return float(pooled["lead_s"][0])


def lead_logo(sw: pl.DataFrame) -> pl.DataFrame:
    rows = []
    for g in sorted(sw["game"].unique().to_list()):
        lead = best_lead(sw.filter(pl.col("game") != g))
        at = sw.filter((pl.col("game") == g) & (pl.col("lead_s") == lead)).row(0, named=True)
        rows.append({"game": g, "logo_lead_s": lead,
                     "shots_checked": at["shots_checked"],
                     "shots_agree": at["shots_agree"]})
    return pl.DataFrame(rows).with_columns(
        rate=pl.col("shots_agree") / pl.col("shots_checked"))


def majority(labels: list[int]) -> int | None:
    """Strict majority of a window's frame labels; none on fewer than
    MIN_FRAMES frames or an even split (06's rule)."""
    if len(labels) < j.MIN_FRAMES:
        return None
    counts = pl.DataFrame({"t": labels}).group_by("t").agg(n=pl.len()).sort(
        ["n", "t"], descending=[True, False])
    if counts.height > 1 and counts["n"][0] == counts["n"][1]:
        return None
    return int(counts["t"][0])


def window(df: pl.DataFrame, period: int, clock: float, lead: float) -> pl.DataFrame:
    lo, hi = clock + lead, clock + lead + j.LOOKBACK_S
    return df.filter((pl.col("period") == period)
                     & (pl.col("game_clock") >= lo) & (pl.col("game_clock") <= hi))


def baseline_game(mom: pl.DataFrame, pbp: pl.DataFrame, roster: pl.DataFrame,
                  lead: float) -> dict:
    ball = (mom.filter(pl.col("entity") == "ball")
            .select("period", "game_clock", "x")
            .unique(subset=["period", "game_clock"], keep="first"))
    home = int(roster.filter(pl.col("side") == "home")["team_id"][0])
    teams = sorted({int(t) for t in roster["team_id"].unique().to_list()})
    away = [t for t in teams if t != home][0]
    shots = pbp.filter(pl.col("is_fga") & (pl.col("team_id") != 0))
    # one bit per period: does the home team attack x > 47?
    home_right: dict[int, bool] = {}
    for p in sorted(shots["period"].unique().to_list()):
        vals = []
        for ev in shots.filter(pl.col("period") == p).iter_rows(named=True):
            w = window(ball, p, ev["secs_left"], lead)
            if w.height:
                s = 1.0 if ev["team_id"] == home else -1.0
                vals.append(s * (float(w["x"].mean()) - HALF_COURT_X))
        if vals:
            home_right[p] = float(pl.Series(vals).median()) > 0
    out = {}
    for kind, flag in (("shots", "is_fga"), ("to", "is_turnover")):
        checked = agree = 0
        for ev in pbp.filter(pl.col(flag) & (pl.col("team_id") != 0)).iter_rows(named=True):
            p = ev["period"]
            if p not in home_right:
                continue
            w = window(ball, p, ev["secs_left"], lead)
            right_team = home if home_right[p] else away
            left_team = away if home_right[p] else home
            labels = [right_team if x > HALF_COURT_X else left_team for x in w["x"].to_list()]
            lab = majority(labels)
            if lab is None:
                continue
            checked += 1
            agree += lab == ev["team_id"]
        out[f"{kind}_checked"], out[f"{kind}_agree"] = checked, agree
    return out


def halves_game(poss: pl.DataFrame, pbp: pl.DataFrame) -> list[dict]:
    rows = []
    for half, periods in (("first", [1, 2]), ("second", None)):
        sel = (pl.col("period").is_in(periods) if periods
               else pl.col("period") >= 3)
        sub = pbp.filter(sel)
        best_l, best_r, best_n, best_a = j.LEAD_GRID[0], -1.0, 0, 0
        for lead in j.LEAD_GRID:
            agree, n = j.shot_agreement(poss, sub, lead)
            rate = agree / n if n else 0.0
            if rate > best_r:
                best_l, best_r, best_n, best_a = lead, rate, n, agree
        rows.append({"half": half, "best_lead_s": best_l,
                     "shots_checked": best_n, "shots_agree": best_a})
    return rows


def compute() -> int:
    sw = pl.read_csv(OUT / "lead_sweep.csv")
    lead_logo(sw).write_csv(OUT / "lead_logo.csv")
    val = pl.read_csv(OUT / "possession_validation.csv")
    leads = dict(val.select("game", "calibrated_lead_s").iter_rows())
    abst, base, halves = [], [], []
    for path in sorted(MOM_DIR.glob("*.parquet")):
        g = path.stem
        mom = pl.read_parquet(path)
        pbp = j.load_pbp(PBP_DIR / path.name)
        roster = pl.read_parquet(ROSTER_DIR / path.name)
        poss = a3.possession_frames(mom)
        lead = leads[g]
        v = val.filter(pl.col("game") == g).row(0, named=True)
        abst.append({
            "game": g,
            "fga_events": pbp.filter(pl.col("is_fga") & (pl.col("team_id") != 0)).height,
            "fga_checked": v["fga_checked"],
            "to_events": pbp.filter(pl.col("is_turnover") & (pl.col("team_id") != 0)).height,
            "to_checked": v["to_checked"]})
        base.append({"game": g, "lead_s": lead, **baseline_game(mom, pbp, roster, lead)})
        for r in halves_game(poss, pbp):
            halves.append({"game": g, **r, "game_lead_s": lead})
        print(f"  {g}", flush=True)
    pl.DataFrame(abst).write_csv(OUT / "possession_abstentions.csv")
    pl.DataFrame(base).write_csv(OUT / "baseline_ball_half.csv")
    (pl.DataFrame(halves)
     .with_columns(rate=pl.col("shots_agree") / pl.col("shots_checked"),
                   shift_s=(pl.col("best_lead_s") - pl.col("game_lead_s")).abs())
     .write_csv(OUT / "lead_halves.csv"))
    print("wrote output/lead_logo.csv, output/possession_abstentions.csv, "
          "output/baseline_ball_half.csv, output/lead_halves.csv")
    return 0


def check() -> int:
    fails = []
    sw = pl.read_csv(OUT / "lead_sweep.csv")
    if not lead_logo(sw).equals(pl.read_csv(OUT / "lead_logo.csv")):
        fails.append("lead_logo.csv does not rebuild from lead_sweep.csv")
    val = pl.read_csv(OUT / "possession_validation.csv")
    ab = pl.read_csv(OUT / "possession_abstentions.csv").join(val, on="game", suffix="_v")
    if ab.height != val.height or not (
            (ab["fga_checked"] == ab["fga_checked_v"]).all()
            and (ab["to_checked"] == ab["to_checked_v"]).all()):
        fails.append("possession_abstentions.csv labeled counts differ from 06's")
    base = pl.read_csv(OUT / "baseline_ball_half.csv").join(val, on="game")
    if base.height != val.height or not (base["lead_s"] == base["calibrated_lead_s"]).all():
        fails.append("baseline_ball_half.csv leads differ from 06's calibrated leads")
    hv = pl.read_csv(OUT / "lead_halves.csv")
    if hv.height != 2 * val.height:
        fails.append("lead_halves.csv does not have two halves per game")
    for f in fails:
        print("FAIL", f)
    print("VALIDATION EXTRAS", "FAILED" if fails else
          f"PASSED: leave-one-game-out table rebuilds; abstention and baseline "
          f"tables agree with 06 in all {val.height} games")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    return check() if ap.parse_args().check else compute()


if __name__ == "__main__":
    sys.exit(main())
