"""Write every analysis number in README.md from the committed output CSVs.

Same discipline as the rest of the family (see shot-quality-study's
04_findings.py): numbers in the prose are read from output/, never typed.
This study's README keeps hand-written prose OUTSIDE marker-delimited
regions; this script owns only the text between

    <!-- gen:NAME --> ... <!-- /gen:NAME -->

for NAME in: scale, findings, validation, limitations, modern.

Numbers that are properties of the source rather than computed results
(25 Hz, 2015-16, season labels, camera counts, thresholds like the 25 ft/s
glitch filter or the 2-second label window) stay literal prose. So do a few
one-off diagnostics (the half-game robustness figures) that 06 prints but
does not commit to output/. The naive-join and fixed-lead agreement rates
come from 11_join_diagnostics.py's lead_pooled.csv and lead_bands.csv.

The generator writes PLAIN text. <abbr> hover annotations inside the
regions are owned by ../basketball-analysis-tools/glossary.py; run
`glossary.py --sync` after this script. `--check` strips those tags before
comparing, so the round trip is idempotent.

Run:   python python/08_findings.py           rewrite the README regions
       python python/08_findings.py --check   verify README matches output/
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
README = ROOT / "README.md"

sys.path.insert(0, str(ROOT.parent / "basketball-analysis-tools"))
try:
    from glossary import strip_abbr
except ImportError:  # tools repo not checked out next door: replicate
    _ABBR = re.compile(r'<abbr title="[^"]*">([^<]*)</abbr>')

    def strip_abbr(text: str) -> str:
        return _ABBR.sub(r"\1", text)

import importlib.util

_spec = importlib.util.spec_from_file_location(
    "frame_coverage", Path(__file__).resolve().parent / "09_frame_coverage.py")
FC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(FC)  # the coverage gate's thresholds, named in the README

MPH_PER_FTS = 3600 / 5280
MINUS = "−"  # the README's tables use a true minus sign
MIN_LIVE_MINUTES = 20


def signed(x: float, nd: int = 2) -> str:
    return f"{x:+.{nd}f}".replace("-", MINUS)


# ---------------------------------------------------------------- sections


def scale_section() -> str:
    # 09_frame_coverage.py counts each game's frames (distinct period and
    # game-clock instants after de-duplication) and its position rows (up to
    # 11 per frame: ten players and the ball). Until November 28, 2026 this
    # line called the position rows "frames", which overstated the frame
    # count about elevenfold.
    c = pl.read_csv(OUT / "frame_counts.csv")
    n_games = c.height
    frames = int(c["frames"].sum())
    rows_m = c["position_rows"].sum() / 1e6
    return f"""\
**What this uses:** raw optical tracking: x, y (and z for the ball) at **25 frames
per second** for all ten players and the ball. {n_games} games, **{frames:,} de-duplicated
frames** ({rows_m:.1f} million player and ball positions)."""


def possession_numbers() -> dict[str, str]:
    p = pl.read_csv(OUT / "possession_validation.csv")
    fga_rate = p["fga_agree"].sum() / p["fga_checked"].sum()
    to_rate = p["to_agree"].sum() / p["to_checked"].sum()
    # 11_join_diagnostics.py's sweep summaries (same window_label as 06)
    pooled = pl.read_csv(OUT / "lead_pooled.csv")
    bands = pl.read_csv(OUT / "lead_bands.csv")
    naive = pooled.filter(pl.col("lead_s") == 1.0).row(0, named=True)
    fixed = pooled.sort(["rate", "lead_s"], descending=[True, False]).row(0, named=True)
    worst = bands.sort("same_clock_rate").row(0, named=True)
    return {
        "lead_range": f"{p['calibrated_lead_s'].min():.1f} to "
                      f"{p['calibrated_lead_s'].max():.1f}",
        "naive_rate": f"{naive['rate']:.0%}",
        "naive_min": f"{naive['games_min_rate']:.0%}",
        "fixed_lead": f"{fixed['lead_s']:g}",
        "fixed_rate": f"{fixed['rate']:.1%}",
        "worst_same": f"{worst['same_clock_rate']:.0%}",
        "worst_best": f"{worst['best_rate']:.0%}",
        "band_min": f"{bands['band_width_s'].min():g}",
        "fga_rate": f"{fga_rate:.1%}",
        "fga_n": f"{p['fga_checked'].sum():,}",
        "to_rate": f"{to_rate:.1%}",
        "to_n": f"{p['to_checked'].sum():,}",
        **extras_numbers(),
    }


def interval(name: str) -> dict:
    """One row of 14_intervals.py's table (game-cluster bootstrap)."""
    t = pl.read_csv(OUT / "intervals.csv").filter(pl.col("quantity") == name)
    assert t.height == 1, f"intervals.csv has no single row for {name}"
    return t.row(0, named=True)


def pct_iv(name: str, nd: int = 1) -> str:
    r = interval(name)
    return f"{r['lo']:.{nd}%} to {r['hi']:.{nd}%}"


def pts(x: float, nd: int = 1, sign: bool = False) -> str:
    """A proportion difference in percentage points, true minus sign."""
    s = f"{x * 100:+.{nd}f}" if sign else f"{x * 100:.{nd}f}"
    return s.replace("-", MINUS)


def pts_floor(x: float, nd: int = 1) -> str:
    """A lower interval bound in signed percentage points, rounded DOWN, so
    a bound of +0.06 points prints +0.0 rather than a rounded-up +0.1 that
    would claim more distance from zero than the data show."""
    k = 10 ** nd
    return pts(math.floor(x * 100 * k + 1e-9) / k / 100, nd, sign=True)


def extras_numbers() -> dict[str, str]:
    """13_validation_extras.py's tables: held-out shots, abstentions, the
    ball-half baseline, and the per-half calibration."""
    logo = pl.read_csv(OUT / "lead_logo.csv")
    ab = pl.read_csv(OUT / "possession_abstentions.csv")
    p = pl.read_csv(OUT / "possession_validation.csv")
    base = pl.read_csv(OUT / "baseline_ball_half.csv")
    hv = pl.read_csv(OUT / "lead_halves.csv")
    fga_ev, to_ev = ab["fga_events"].sum(), ab["to_events"].sum()
    fga_drop = fga_ev - ab["fga_checked"].sum()
    to_drop = to_ev - ab["to_checked"].sum()
    logo_leads = sorted(set(logo["logo_lead_s"].to_list()))
    hm_s = interval("heuristic_minus_baseline_shots")
    hm_t = interval("heuristic_minus_baseline_turnovers")
    return {
        "logo_rate": f"{logo['shots_agree'].sum() / logo['shots_checked'].sum():.1%}",
        "logo_n": f"{logo['shots_checked'].sum():,}",
        "logo_leads": " to ".join(f"{x:g}" for x in (logo_leads[0], logo_leads[-1])),
        "fga_iv": pct_iv("shot_agreement_in_sample"),
        "logo_iv": pct_iv("shot_agreement_held_out_game"),
        "to_iv": pct_iv("turnover_agreement"),
        "base_shot_rate": f"{base['shots_agree'].sum() / base['shots_checked'].sum():.1%}",
        "base_shot_n": f"{base['shots_checked'].sum():,}",
        "base_shot_iv": pct_iv("baseline_shot_agreement"),
        "base_to_rate": f"{base['to_agree'].sum() / base['to_checked'].sum():.1%}",
        "base_to_n": f"{base['to_checked'].sum():,}",
        "base_to_iv": pct_iv("baseline_turnover_agreement"),
        "gain_shots": pts(hm_s["estimate"]),
        "gain_shots_iv": f"{pts(hm_s['lo'])} to {pts(hm_s['hi'])}",
        "gain_to": pts(hm_t["estimate"]),
        "gain_to_iv": f"{pts(hm_t['lo'])} to {pts(hm_t['hi'])}",
        "fga_events": f"{fga_ev:,}", "fga_drop": f"{fga_drop:,}",
        "fga_drop_pct": f"{fga_drop / fga_ev:.1%}",
        "to_events": f"{to_ev:,}", "to_drop": f"{to_drop:,}",
        "fga_as_miss": f"{p['fga_agree'].sum() / fga_ev:.1%}",
        "to_as_miss": f"{p['to_agree'].sum() / to_ev:.1%}",
        "half_moved": f"{(hv['shift_s'] > 0).sum()}",
        "half_n": f"{hv.height}",
        "half_max_shift": f"{hv['shift_s'].max():g}",
        "half_lo": f"{hv['rate'].min():.0%}",
        "half_hi": f"{hv['rate'].max():.0%}",
    }


def workload_kept() -> tuple[pl.DataFrame, int, int]:
    """Workload rows in the analysis, with kept and total game counts."""
    w = pl.read_csv(OUT / "player_workload.csv")
    kept = w.filter(pl.col("in_workload"))
    return kept, kept["game"].n_unique(), w["game"].n_unique()


def excluded_numbers(w_all: pl.DataFrame) -> dict[str, str]:
    """Clock coverage of the games left out of workload, from 09's table."""
    out = w_all.filter(~pl.col("in_workload"))["game"].unique().to_list()
    fc = pl.read_csv(OUT / "frame_coverage.csv").filter(pl.col("game").is_in(out))
    per_game = fc.group_by("game").agg(pl.col("distinct").sum() / pl.col("expected").sum())
    missing = (1 - per_game["distinct"]).sort()
    tv = pl.read_csv(OUT / "trackv3_games.csv").filter(pl.col("game").is_in(out))
    short = (1 - tv["dist_ratio"]).sort()
    # The kept games pass the gate; most of them still miss some clock.
    kc = pl.read_csv(OUT / "frame_coverage.csv").filter(~pl.col("game").is_in(out))
    kept_cov = kc.group_by("game").agg(pl.col("distinct").sum() / pl.col("expected").sum())
    full = sorted(" at ".join(g.split(".")[3::2])
                  for g in kept_cov.filter(pl.col("distinct") >= 1)["game"])
    return {"miss_lo": f"{missing[0]:.0%}", "miss_hi": f"{missing[-1]:.0%}",
            "max_gap": f"{fc['start_gap'].max():.0f}",
            "short_lo": f"{short[0]:.0%}", "short_hi": f"{short[-1]:.0%}",
            "n_kept": f"{kept_cov.height}",
            "n_kept_short": f"{kept_cov.height - len(full)}",
            "full_games": " and ".join(full),
            "kept_miss_hi": f"{1 - kept_cov['distinct'].min():.0%}",
            "kept_gap_hi": f"{math.ceil(kc['start_gap'].max())}",
            "game_min": f"{FC.GAME_MIN:.0%}", "period_min": f"{FC.PERIOD_MIN:.0%}",
            "gap_max": f"{FC.START_GAP_MAX:.0f}"}


def findings_section() -> str:
    w, n_kept, n_all = workload_kept()
    ex = excluded_numbers(pl.read_csv(OUT / "player_workload.csv"))
    sub = w.filter(pl.col("live_minutes") >= MIN_LIVE_MINUTES)
    med_miles = f"{sub['dist_miles'].median():.2f}"
    med_min = f"{sub['live_minutes'].median():.1f}"
    med_fts = sub["mean_speed"].median()
    p95_fts = sub["p95_speed"].median()

    s = pl.read_csv(OUT / "spacing_frames.csv")
    med_hull = f"{s['hull_area'].median():.0f}"
    q25, q75 = s["hull_area"].quantile(0.25), s["hull_area"].quantile(0.75)

    pv = possession_numbers()
    d_iv = interval("median_distance_miles")
    h_iv = interval("median_hull_sqft")

    q = pl.read_csv(OUT / "spacing_efg_quartiles.csv").sort("quartile")
    efg_list = " / ".join(f"{v:.1%}" for v in q["efg"])
    share_lo = f"{q['share_3pt'][0]:.1%}"
    share_hi = f"{q['share_3pt'][q.height - 1]:.1%}"
    steady = bool((q["share_3pt"].diff().drop_nulls() > 0).all())
    rises = "rises at every step" if steady else "rises overall"
    naive = pl.read_csv(OUT / "spacing_efg_quartiles_naive.csv").sort("quartile")
    naive_lo, naive_hi = f"{naive['efg'][0]:.0%}", f"{naive['efg'][-1]:.0%}"
    e_iv = interval("efg_widest_minus_tightest")
    s_iv = interval("share3_widest_minus_tightest")
    efg_zero = e_iv["lo"] < 0 < e_iv["hi"]
    efg_read = ("not distinguishable from zero in this data" if efg_zero
                else "distinguishable from zero in this data")
    share_read = ("at the edge of zero" if 0 <= s_iv["lo"] < 0.01 else
                  "above zero" if s_iv["lo"] > 0 else
                  "not distinguishable from zero in this data")

    return f"""\
## 3. Findings

### A. Workload: {med_miles} miles per player-game during live play

Across {w.height} player-games in {n_kept} of the {n_all} games, for the {sub.height} with 20+ live minutes:

| Metric | Median |
|---|---|
| Distance covered | **{med_miles} miles** (95% interval {d_iv["lo"]:.2f} to {d_iv["hi"]:.2f}) |
| Live minutes | **{med_min}** |
| Average speed | **{med_fts:.2f} ft/s** ({med_fts * MPH_PER_FTS:.2f} mph) |
| 95th-percentile speed | **{p95_fts:.1f} ft/s** ({p95_fts * MPH_PER_FTS:.1f} mph) |

Every interval in this README is a 95% game-cluster percentile bootstrap
(`python/14_intervals.py`, `output/intervals.csv`): whole games are drawn
with replacement, because players in one game share its pace, opponents, and
arena. With {n_kept} games here (and 10 elsewhere), the intervals are rough.

**Correction, October 19, 2026.** The first version of this finding used all
{n_all} games. A per-game check against the NBA's own tracking box score
(`BoxScorePlayerTrackV3`) found two games whose players' summed distances ran
{ex["short_lo"]} to {ex["short_hi"]} short of the box score's, and the frames show why: HOU at SAS and DET at IND are missing {ex["miss_lo"]} to
{ex["miss_hi"]} of their game clock, up to {ex["max_gap"]} seconds at a period start. They
are now left out of every workload number; they still count toward the frame
totals, spacing, and the play-by-play join. `09_frame_coverage.py` gates every
game on clock coverage, and `output/frame_coverage.csv` lists each period. The
rule: a game's frames must cover at least {ex["game_min"]} of its game clock, every
period at least {ex["period_min"]}, and every period must start within {ex["gap_max"]} seconds of
its full clock. The {ex["n_kept"]} kept games pass that rule, but {ex["n_kept_short"]} of them still miss
some clock: up to {ex["kept_miss_hi"]} of their game clock, and up to {ex["kept_gap_hi"]} seconds at a period
start, so their workload distances understate a full game's (Section 4).
Only {ex["full_games"]} has frames for its full clock.
`10_trackv3_check.py` gates every kept player-game against that box score
(`output/trackv3_comparison.csv`, one row each, and `output/trackv3_games.csv`).

### B. Spacing: the offense occupies a median {med_hull} sq ft

Convex hull area of the five offensive players, over {s.height:,} sampled frames:

| Statistic | Value |
|---|---|
| Median | **{med_hull} sq ft** (95% interval {h_iv["lo"]:.0f} to {h_iv["hi"]:.0f}) |
| IQR | **{q25:.0f} – {q75:.0f} sq ft** |

The distribution is right-skewed. For scale, a half court is 47 × 50 =
2,350 sq ft, so in these ten games the offense typically occupied only **about
a fifth of the half court**. The long right tail is likely transition, where the
five stretch across far more floor before the defense sets; nothing here tags
transition, so that reading is untested.

### C. The play-by-play join, and the clock-latency trap inside it

The join both README limitations asked for (3 and 5) is now done, and it
contained the most instructive artifact in the study.

**Checking the possession heuristic.** Play-by-play labels possession at
discrete moments: the shooting team had the ball before every shot, the
charged team before every turnover. The naive join, sampling the heuristic one
second before each event's logged clock, produced **{pv["naive_rate"]} agreement, and {pv["naive_min"]} in one game, worse than
a coin flip.** The cause was not the heuristic: **play-by-play clocks trail the
tracking clock by several seconds**, so a small lead lands inside the *next*
possession. Sweeping the lead made agreement climb from {pv["worst_same"]} to {pv["worst_best"]} on the
worst game (`output/lead_sweep.csv`). One fixed lead of {pv["fixed_lead"]} s for every game
reaches {pv["fixed_rate"]} on shots (that lead is the pooled best over all ten
games, so it is in-sample too). Each check below scores the majority label
over a 2-second window of labeled frames, placed at each game's lead before
the play-by-play stamp:

| Check | Agreement | 95% interval | Events |
|---|---|---|---|
| Shots, lead tuned on the same game's shots (in-sample) | **{pv["fga_rate"]}** | {pv["fga_iv"]} | {pv["fga_n"]} |
| Shots, lead chosen on the other nine games (held out by game) | **{pv["logo_rate"]}** | {pv["logo_iv"]} | {pv["logo_n"]} |
| Turnovers, never used to choose a lead (held out) | **{pv["to_rate"]}** | {pv["to_iv"]} | {pv["to_n"]} |
| Baseline, ball-half rule: shots | {pv["base_shot_rate"]} | {pv["base_shot_iv"]} | {pv["base_shot_n"]} |
| Baseline, ball-half rule: turnovers | {pv["base_to_rate"]} | {pv["base_to_iv"]} | {pv["base_to_n"]} |

The first row is the metric the leads were tuned on. Choosing each game's
lead from the other nine games instead (leads of {pv["logo_leads"]} s,
`output/lead_logo.csv`) gives the held-out shot figure. The baseline gives
the ball to whichever team attacks the half of the court the ball is in, with
no nearest-player logic, scored with the same windows and leads
(`output/baseline_ball_half.csv`; the side each team attacks is read from
the shots, a small advantage to the baseline). Over that baseline, the
heuristic adds {pv["gain_shots"]} points on shots ({pv["gain_shots_iv"]}) and {pv["gain_to"]} on
turnovers ({pv["gain_to_iv"]}). Both sides use the leads tuned for the heuristic on
each game's own shots, so the shot gain is in-sample; the turnover gain uses
events that never chose a lead. The window gives no label to {pv["fga_drop"]} of the
{pv["fga_events"]} field-goal attempts ({pv["fga_drop_pct"]}) and {pv["to_drop"]} of the {pv["to_events"]} turnovers
(too few labeled frames, or an even split); counting those as misses gives
{pv["fga_as_miss"]} and {pv["to_as_miss"]} (`output/possession_abstentions.csv`).

What this checks, and what it does not: shots and turnovers sit inside an
established possession, where the ball handler is usually the nearest
player, the easy case. Rebounds, steals, loose balls, and transition are not
tested, and neither is a single frame's label, which is what the spacing
numbers use (they label each sampled frame on its own, with no window vote).

The per-game leads ({pv["lead_range"]} s, in `output/possession_validation.csv`) are not precise measurements
of each arena's delay: in every game, agreement stays within 2 points of its
best across an unbroken band of leads at least {pv["band_min"]} s wide (`output/lead_bands.csv`), so
per-game calibration adds about one point over the single fixed lead, in-sample.

Robustness of the constant-latency assumption: calibrating each half of each
game separately moves the chosen lead in {pv["half_moved"]} of the {pv["half_n"]} halves, by up
to {pv["half_max_shift"]} s, and shot agreement at each half's best lead stays between
{pv["half_lo"]} and {pv["half_hi"]} (`output/lead_halves.csv`). The largest shift is wider
than the 2-second label window, and nothing here tests how a single game-wide
lead scores in the halves that moved, so the assumption is approximate.

**Spacing at the moment of the shot.** With calibrated windows, eFG% across
spacing quartiles reads {efg_list} from tightest to widest. Widest minus
tightest is {pts(e_iv["estimate"], sign=True)} points (95% interval {pts(e_iv["lo"], sign=True)} to {pts(e_iv["hi"], sign=True)}),
{efg_read}: the data rule out a gain of more than about {pts(e_iv["hi"], 0)} points,
but not a loss of up to about {pts(-e_iv["lo"], 0)}. The three-point-attempt share {rises}
({share_lo} → {share_hi}; widest minus tightest {pts(s_iv["estimate"], sign=True)} points,
95% interval {pts_floor(s_iv["lo"])} to {pts(s_iv["hi"], sign=True)}, {share_read}). Neither interval is
adjusted for reporting two contrasts. So in these ten games, shots taken with
wider spacing were more often threes, and no efficiency gain shows.
The quartiles are cut on the same shots, and nothing adjusts for shot type,
transition, or putbacks: shots with wider spacing are more often threes, so
shot mix alone could hide or create an efficiency difference. The instructive
part: **the uncalibrated join produced a strong "wider = better shots" gradient
({naive_lo} → {naive_hi}) that was mostly an artifact of sampling spacing in the
wrong window** (calibrated, any gain is at most about {pts(e_iv["hi"], 0)} points). A junior
analyst ships that chart; it survives review because it confirms what everyone
already believes. `figures/fig3_spacing_vs_efg.png` shows the calibrated
version and says so in the subtitle."""


def validation_section() -> str:
    v = pl.read_csv(OUT / "validation_vs_official.csv")
    assert (v["status"] == "PASS").all(), "validation_vs_official has a FAIL"
    row = {r["metric"]: r for r in v.iter_rows(named=True)}
    dist = row["median distance per game (miles)"]
    mins = row["median minutes per game"]
    speed = row["median average speed (mph)"]

    w, _, _ = workload_kept()
    sub = w.filter(pl.col("live_minutes") >= MIN_LIVE_MINUTES)
    med_max = f"{sub['max_speed'].median():.1f}"
    near_cap = f"{(sub['max_speed'] >= 24.5).mean():.0%}"
    near_cap_all = f"{(w['max_speed'] >= 24.5).mean():.0%}"
    frames_scale = f"~{int(round(sub['frames'].median() / 10000)) * 10000:,}"
    p95 = f"{sub['p95_speed'].median():.1f}"

    # The matched-game box score (10_trackv3_check.py) for the same
    # player-games as the medians above, and the pace ratio its gate uses.
    c = pl.read_csv(OUT / "trackv3_comparison.csv")
    same = c.filter(pl.col("in_workload") & (pl.col("live_minutes") >= MIN_LIVE_MINUTES))
    pace = c.filter(pl.col("in_workload") & (pl.col("off_min") >= 5))
    short = (1 - same["dist_ratio"].median()) * 100
    # Official minutes per game: one value for every regulation game, or the
    # sentence about game-clock time below is wrong.
    tg = pl.read_csv(OUT / "trackv3_games.csv")
    reg = tg.filter(pl.col("off_min") < 500)["off_min"].round(1).unique()
    assert reg.len() == 1, f"regulation games disagree on official minutes: {reg.to_list()}"
    reg_min = float(reg[0])

    return f"""\
## 4. Validation

### The check that matters: the NBA's tracking box score for the same games

The NBA's `BoxScorePlayerTrackV3` gives each player's distance and minutes
for these exact games, computed by the vendor from the same SportVU feed.
For the same {same.height} player-games (20+ live minutes, {same["game"].n_unique()} games), it gives a
median of {same["off_dist"].median():.2f} miles in {same["off_min"].median():.1f} official minutes, against this
pipeline's {same["dist_miles"].median():.2f} miles in {same["live_minutes"].median():.1f} live minutes: a median
distance ratio of {same["dist_ratio"].median():.2f}. Official minutes are game-clock time (they sum
to {reg_min:.0f} in every regulation game, ten players times 48 minutes), so the gap is
not dead-ball time. It is missing frames: the pipeline counts only clock time
that has tracking frames, and each game's minute ratio tracks its frame
coverage (`output/trackv3_games.csv`, `output/frame_coverage.csv`; see
Finding A). Distance runs about {short:.0f}% short at the median for that reason, so
the {same["dist_miles"].median():.2f}-mile workload median understates a full game. Distance per minute
removes the gap: the median pace ratio over the {pace.height} kept player-games with 5+
official minutes is {pace["pace_ratio"].median():.2f}, and `10_trackv3_check.py` gates every one
of them.

What these distance checks cover: parsing, de-duplication, the clock-based
time step, and the coordinate scale. They say nothing about the possession
label or the spacing hull; those rest only on the play-by-play join
(Finding C).

### A sanity check: the league's season medians

The NBA also publishes season aggregates through
`LeagueDashPtStats(pt_measure_type="SpeedDistance")` for 2015-16. The medians
below compare different quantities: live minutes in single games here,
against season averages of minutes on the game clock for players with
20+ minutes per game. The close match therefore comes partly from those
population differences, and is closer than the quantities warrant; the box
score above is the like-for-like check.

| Metric | This pipeline | NBA official | Difference |
|---|---|---|---|
| Median distance per game | **{dist["local"]:.2f} mi** | **{dist["official"]:.2f} mi** | {signed(dist["diff"])} |
| Median minutes per game | **{mins["local"]:.2f}** | **{mins["official"]:.2f}** | {signed(mins["diff"])} |
| Median average speed | **{speed["local"]:.2f} mph** | **{speed["official"]:.2f} mph** | {signed(speed["diff"])} |

`04_validate.py` exits non-zero if any of these drift outside tolerance.

**What these checks would not catch: frames repeated exactly.** The raw archive
repeats the same instants across overlapping event windows. This pipeline
times each step from the game clock, so an exact repeat gets a time step of
zero and drops out: a game's frames stacked three times give the same
distances and live minutes (`tests/python/test_workload_duplicates.py`). If
the de-duplication step were skipped and the repeats were exact, these
distance checks would still pass. The inflation that step prevents applies
to anything counted or timed by frames: the frame counts at the top, and any
duration taken as frames times the frame interval.

### A statistic that did not survive: top speed

The first version of this analysis reported median top speed as {med_max} ft/s. That
number is meaningless.

**{near_cap} of players' observed maximum sits within 0.5 ft/s of the 25 ft/s glitch
filter.** The statistic was measuring the threshold, not the athlete. Optical
tracking produces occasional single-frame position jumps, and a maximum over {frames_scale}
frames usually ends up at the filter: it does for {near_cap} of the {sub.height} player-games with
20+ live minutes, and {near_cap_all} of all {w.height} kept player-games.

Top speed is therefore **not reported as a finding**. The 95th percentile
({p95} ft/s) is stable across players and games and is used instead. `max_speed`
stays in the output CSV, flagged as diagnostic only.

The general lesson: **an extreme-value statistic on noisy sensor data measures the
noise.** Ranking players by tracked top speed would have produced a leaderboard of
whoever got the worst camera frame."""


def limitations_section() -> str:
    pv = possession_numbers()
    e_iv = interval("efg_widest_minus_tightest")
    ex = excluded_numbers(pl.read_csv(OUT / "player_workload.csv"))
    return f"""\
## 5. Limitations

1. **The data is 2015-16.** Ten seasons stale, pre-dating the pace-and-space peak.
   Nothing here should be read as describing current NBA basketball. This study
   found no public raw tracking for any later season.
2. **Ten games, early January 2016.** Chosen deterministically (alphabetically first
   in the archive) for reproducibility. Not a random sample of the season, so
   team-level numbers are not league-representative, and the per-game clock
   offsets describe these ten arenas only. Two of the ten miss too much of
   their game clock and are left out of the workload numbers; {ex["n_kept_short"]} of the other
   {ex["n_kept"]} also miss some clock, so their distances understate a full game (see
   Finding A).
3. **Possession is a heuristic.** Its 2-second window vote agrees with the
   play-by-play on {pv["fga_rate"]} of shots in-sample (the leads were tuned on those
   shots), {pv["logo_rate"]} with each game's lead chosen on the other nine games, and
   {pv["to_rate"]} on turnovers, which never chose a lead; a ball-half rule with no
   nearest-player logic scores {pv["base_shot_rate"]} and {pv["base_to_rate"]} (see Finding C). These
   events sit inside established possessions. Loose balls, steals, contested
   rebounds, transition, and single-frame labels are not tested, and the
   latency calibration assumes the offset is constant within a game.
4. **Spacing is convex hull area only.** It treats a well-spaced five-out set and a
   set with one player stranded in a corner as similar if the hulls match. It says
   nothing about whether the spacing was *useful*: no defender positions, no
   shot-quality outcome.
5. **Shot-outcome join**, now done (Finding C): spacing-at-shot vs eFG%, with
   the clock-latency artifact documented. Ten games is a small sample for it:
   the widest-minus-tightest eFG% difference has a 95% interval of
   {pts(e_iv["lo"], sign=True)} to {pts(e_iv["hi"], sign=True)} points, which rules out a large gain in this
   data, not a loss, and not a small gain. Nothing adjusts for shot type.
6. **Listed positions come from the game log**, not from where players actually
   stood."""


def modern_section() -> str:
    t = pl.read_csv(OUT / "modern_movement_trend.csv").sort("season")
    v = pl.read_csv(OUT / "modern_validation.csv")
    assert v["passed"].all(), "modern_validation has a failing season"
    assert v.height == t.height, "trend and validation season counts differ"
    recon_exp = round(math.log10(v["value"].median()))

    recent = t.tail(3)["miles_per_team_game"]
    lo, hi = recent.min(), recent.max()
    first = t.filter(pl.col("season") == "2013-14")["miles_per_team_game"][0]
    y16 = t.filter(pl.col("season") == "2015-16")["miles_per_team_game"][0]
    gap = (1 - y16 / ((lo + hi) / 2)) * 100
    fast = t.sort("avg_speed_mph_min_weighted").row(-1, named=True)

    return f"""\
## 7. Modern coverage: the aggregate half is current

The raw-frames half of this study is frozen in 2015-16 because the league
has published no raw tracking since. The aggregate half is not frozen.
`python/07_modern_aggregates.py` harvests
`LeagueDashPtStats(pt_measure_type="SpeedDistance")` for every season of
the tracking era, 2013-14 through 2025-26, at both player and team level,
and gates itself the family way: the player table's league totals must
reconcile with the independently queried team table, every season
(observed agreement ~1e{recon_exp}; `output/modern_validation.csv`).

The longitudinal read (`output/modern_movement_trend.csv`,
`figures/fig4_modern_movement.html`): teams now cover about {lo:.1f} to {hi:.1f}
miles per game, up from {first:.1f} in 2013-14. The raw-frames season analyzed
above (2015-16, {y16:.2f}) sits at the low end of the modern range, roughly {gap:.0f}%
below current movement volume. {fast["season"]} posts the fastest minutes-weighted
average speed of the tracking era ({fast["avg_speed_mph_min_weighted"]:.2f} mph). Context worth carrying into
any workload claim built on the 2015-16 sample."""


SECTIONS = {
    "scale": scale_section,
    "findings": findings_section,
    "validation": validation_section,
    "limitations": limitations_section,
    "modern": modern_section,
}


# ------------------------------------------------------------------ splice


def _pattern(name: str) -> re.Pattern[str]:
    return re.compile(
        rf"(<!-- gen:{name} -->\n)(.*?)(\n<!-- /gen:{name} -->)", re.S)


def splice(text: str, name: str, body: str) -> str:
    pat = _pattern(name)
    if not pat.search(text):
        raise SystemExit(f"README is missing markers for gen:{name}")
    return pat.sub(lambda m: m.group(1) + body + m.group(3), text)


def committed_region(text: str, name: str) -> str:
    m = _pattern(name).search(text)
    if not m:
        raise SystemExit(f"README is missing markers for gen:{name}")
    return m.group(2)


def main(argv: list[str]) -> int:
    check = "--check" in argv
    text = README.read_text(encoding="utf-8")
    generated = {name: fn() for name, fn in SECTIONS.items()}

    if check:
        bad = [name for name, body in generated.items()
               if strip_abbr(committed_region(text, name)) != body]
        if bad:
            for name in bad:
                print(f"gen:{name}: committed README region does not match "
                      f"regeneration from output/")
            print(f"TRACKING FINDINGS CHECK FAILED: {len(bad)} of "
                  f"{len(generated)} regions stale (rerun 08_findings.py "
                  f"then glossary.py --sync)")
            return 1
        print(f"TRACKING FINDINGS CHECK PASSED: all {len(generated)} README "
              f"regions regenerate from output/")
        return 0

    for name, body in generated.items():
        text = splice(text, name, body)
    README.write_text(text, encoding="utf-8")
    print(f"Updated {len(generated)} generated regions in {README}")
    print("Now run: python ../basketball-analysis-tools/glossary.py --sync")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
