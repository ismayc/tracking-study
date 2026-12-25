# Spatiotemporal tracking study: raw SportVU player movement

Raw spatiotemporal tracking at full scale, in the [basketball-data-science](https://github.com/ismayc/basketball-data-science)
family: the heaviest public basketball dataset there is.

<!-- gen:scale -->
**What this uses:** raw optical tracking: x, y (and z for the ball) at **25 frames
per second** for all ten players and the ball. 10 games, **686,381 de-duplicated
frames** (7.5 million player and ball positions).
<!-- /gen:scale -->

---

<!-- terms -->
> **Terms used in this analysis.** Dotted-underlined terms anywhere below repeat these definitions on hover ([full glossary](https://github.com/ismayc/basketball-data-science/blob/main/docs/glossary.md)).
>
> - **eFG%**: Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.
> - **SportVU**: The NBA's 2013-16 optical tracking system: x,y for all ten players (plus z for the ball) at 25 frames per second.
<!-- /terms -->

## 1. Is public NBA tracking data actually available?

Short answer: **raw tracking, yes, but only a frozen 2015-16 archive. Nothing
current.**

| Source | Granularity | Public? | Used here |
|---|---|---|---|
| **<abbr title="The NBA's 2013-16 optical tracking system: x,y for all ten players (plus z for the ball) at 25 frames per second.">SportVU</abbr> raw game logs, 2015-16** | 25 Hz x/y/z, 11 entities | Yes, via GitHub mirrors | ✅ **primary** |
| `LeagueDashPtStats` (Second Spectrum) | Season aggregates per player | Yes, live | ✅ validation only |
| `PlayByPlayV3` `xLegacy`/`yLegacy` | Shot location per event | Yes, live | see [playbyplay-study](https://github.com/ismayc/playbyplay-study) |
| `ShotChartDetail` | Shot x/y + clock, ~102k shots/season | Yes, live | see [playbyplay-study](https://github.com/ismayc/playbyplay-study) |
| Second Spectrum raw feed (league tracking 2017-18 to 2022-23) | 25 Hz | **No**: teams/licensees only (unverified) | ✗ |
| Hawk-Eye skeletal tracking (2023-24 to present) | 29 points per player | **No**: teams only (unverified) | ✗ |

### Provenance of the raw data

The NBA installed <abbr title="The NBA's 2013-16 optical tracking system: x,y for all ten players (plus z for the ball) at 25 frames per second.">SportVU</abbr> optical tracking (six cameras per arena) league-wide
from 2013-14, and the logs hold 25 frames per second. The raw game logs were
public for a time; the league then stopped public access, and Second Spectrum
replaced <abbr title="The NBA's 2013-16 optical tracking system: x,y for all ten players (plus z for the ball) at 25 frames per second.">SportVU</abbr> from 2017-18, then Hawk-Eye from 2023-24. Sources, and which
of these facts are unverified, are in [DATA_SOURCES.md](DATA_SOURCES.md).
Before access closed, the logs were archived on GitHub:

- **Primary mirror used:** [`linouk23/NBA-Player-Movements`](https://github.com/linouk23/NBA-Player-Movements), `data/2016.NBA.Raw.SportVU.Game.Logs/`, **636 games**, ~6 MB each (7z)
- **Upstream archive:** [`neilmj/BasketballData`](https://github.com/neilmj/BasketballData)
- **Backup mirror:** [`sealneaward/nba-movement-data`](https://github.com/sealneaward/nba-movement-data), explicitly created as a backup after the NBA closed public access

**This means the raw data is ten seasons stale.** Findings describe 2015-16
basketball, not today's. That is a hard limitation of what is public, not a design
choice. It is exactly why teams' internal tracking feeds are valuable.

### Raw JSON schema

```
gameid, gamedate
events[]                    one per play-by-play event
  eventId
  home / visitor            team metadata + roster (name, playerid, jersey, position)
  moments[]                 ~25 per second
    [ period,
      utc_ms,
      game_clock_sec,       seconds remaining in period
      shot_clock_sec,       may be null
      None,
      positions[] ]         11 entries: ball first, then 10 players
                            each [team_id, player_id, x, y, z]
```

Court coordinates are feet on a 94 × 50 court. Ball rows carry `team_id = -1,
player_id = -1` and `z` = height in feet; player `z` is 0.

---

## 2. Pipeline

```
python/01_download_sportvu.py   GitHub mirror -> data/raw_sportvu/*.json   (~100 MB/game)
python/02_parse_moments.py      JSON          -> data/moments/*.parquet    (de-duplicated)
python/03_analysis.py           workload + spacing -> output/, figures/
python/04_validate.py           check against the NBA's own published aggregates
python/05_harvest_pbp.py        play-by-play for the same 10 games
python/06_possession_join.py    tracking <-> pbp join: heuristic validation + spacing-at-shot
python/07_modern_aggregates.py  published tracking aggregates, 2013-14 through 2025-26
python/08_findings.py           README numbers from output/
python/09_frame_coverage.py     per-game clock coverage gate; owns the workload exclusions; frame counts
python/10_trackv3_check.py      per-player-game gate against the NBA's tracking box score
python/11_join_diagnostics.py   lead sweep, naive join, and the example tables the diagrams use
python/12_diagrams.py           explainer SVGs from committed tables
python/13_validation_extras.py  held-out-game shot agreement, abstentions, ball-half baseline, per-half leads
python/14_intervals.py          game-cluster bootstrap intervals for every headline number
python/15_reconcile.py          the R and Python tables must agree (the reconcile gate)

R/functions.R                   the R implementation (tidyverse), written apart from the Python
R/01_frames.R                   data/moments + data/pbp + data/rosters -> output/*_r.csv
R/02_tables.R                   R summaries, modern aggregates, validation, and the R intervals
```

### Two implementations, and where they start

Every stage from the committed, de-duplicated frames onward is implemented
twice: in Python (`python/`, polars) and in R (`R/`, tidyverse). Each reads
the same raw committed inputs (`data/moments/`, `data/pbp/`, `data/rosters/`,
the frozen box score, and the cached league aggregates), and neither reads
the other's tables. `python/15_reconcile.py` compares the two and fails on
any mismatch: counts, labels, chosen leads, and point estimates must agree to
`TOL_EXACT`, and bootstrap interval endpoints, which come from different
random draws in the two languages, must agree within `TOL_INTERVAL` of the
interval's width (both constants are stated in the script).

R does not reimplement `01_download_sportvu.py` or `02_parse_moments.py`. The
raw <abbr title="The NBA's 2013-16 optical tracking system: x,y for all ten players (plus z for the ball) at 25 frames per second.">SportVU</abbr> JSON (`data/raw_sportvu/`, about a gigabyte) is not committed, so
the JSON parse and the de-duplication run in Python only, and R starts from
their committed output, `data/moments/`. The API harvests (the play-by-play
harvest and the harvest mode of the modern-aggregates script) are not
reimplemented either; R reads their committed caches. Figures and diagrams
are drawn in Python only.

```bash
Rscript R/01_frames.R         # every per-frame stage, all ten games
Rscript R/02_tables.R         # summaries and intervals from R's own tables
python python/15_reconcile.py
```

```bash
pip install nba_api polars plotly kaleido py7zr requests scipy numpy pyarrow
python python/01_download_sportvu.py --games 10   # ~1 GB of JSON
python python/02_parse_moments.py
python python/03_analysis.py
python python/04_validate.py
```

### The de-duplication trap: the most important step in this repo

<abbr title="The NBA's 2013-16 optical tracking system: x,y for all ten players (plus z for the ball) at 25 frames per second.">SportVU</abbr> logs are organized **by play-by-play event**, and consecutive events
**re-report overlapping windows of frames**. The same instant in the game appears in
several events.

Measured across the 10 games when the raw files were parsed: **3.07× duplication**.
`02_parse_moments.py` printed that factor to the console. The raw JSON is not
committed, and no committed file keeps the factor, so it is not reproducible
from committed files.

Counting raw event rows as frames would inflate the frame count by that factor,
and with it any duration or distance timed by counting frames. This pipeline
times each step from the game clock instead, so an exact repeat of an instant
gets a time step of zero and drops out: its distances and live minutes would
not change, and Section 4's distance checks would not catch a skipped
de-duplication. Frames are keyed on `(period, game_clock, player_id)` and
de-duplicated on that key; `02_parse_moments.py` prints the factor it removed for
every game rather than doing it silently.

This is the single most common error in public analyses of this dataset.
Section 4 explains which checks would and would not catch it.

### Other documented decisions

| Decision | Value | Why |
|---|---|---|
| `dt` from the **game clock**, not wall clock | none | Frames where the clock is stopped get `dt = 0` and drop out. Distance is then movement during **live play**, which is the meaningful denominator |
| Max plausible speed | 25 ft/s | Above this is a tracking glitch, not a human. **See the caveat in Section 4** |
| Possession = team of nearest player to ball | ≤ 4 ft, ball below 10 ft | The height condition removes shots in flight and lobs, when the nearest player is not the one in control |
| Spacing subsample | every 5th frame (5 Hz) | Spacing does not change meaningfully at 25 Hz; this makes ~117k convex hulls tractable |

---

<!-- gen:findings -->
## 3. Findings

### A. Workload: 2.02 miles per player-game during live play

Across 167 player-games in 8 of the 10 games, for the 102 with 20+ live minutes:

| Metric | Median |
|---|---|
| Distance covered | **2.02 miles** (95% interval 1.82 to 2.22) |
| Live minutes | **28.3** |
| Average speed | **6.20 ft/s** (4.23 mph) |
| 95th-percentile speed | **14.8 ft/s** (10.1 mph) |

Every interval in this README is a 95% game-cluster percentile bootstrap
(`python/14_intervals.py`, `output/intervals.csv`): whole games are drawn
with replacement, because players in one game share its pace, opponents, and
arena. With 8 games here (and 10 elsewhere), the intervals are rough.

**Correction, October 19, 2026.** The first version of this finding used all
10 games. A per-game check against the NBA's own tracking box score
(`BoxScorePlayerTrackV3`) found two games whose players' summed distances ran
13% to 21% short of the box score's, and the frames show why: HOU at SAS and DET at IND are missing 13% to
22% of their game clock, up to 43 seconds at a period start. They
are now left out of every workload number; they still count toward the frame
totals, spacing, and the play-by-play join. `09_frame_coverage.py` gates every
game on clock coverage, and `output/frame_coverage.csv` lists each period. The
rule: a game's frames must cover at least 85% of its game clock, every
period at least 75%, and every period must start within 30 seconds of
its full clock. The 8 kept games pass that rule, but 7 of them still miss
some clock: up to 10% of their game clock, and up to 23 seconds at a period
start, so their workload distances understate a full game's (Section 4).
Only DEN at GSW has frames for its full clock.
`10_trackv3_check.py` gates every kept player-game against that box score
(`output/trackv3_comparison.csv`, one row each, and `output/trackv3_games.csv`).

### B. Spacing: the offense occupies a median 529 sq ft

Convex hull area of the five offensive players, over 116,801 sampled frames:

| Statistic | Value |
|---|---|
| Median | **529 sq ft** (95% interval 516 to 540) |
| IQR | **370 – 708 sq ft** |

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
second before each event's logged clock, produced **67% agreement, and 43% in one game, worse than
a coin flip.** The cause was not the heuristic: **play-by-play clocks trail the
tracking clock by several seconds**, so a small lead lands inside the *next*
possession. Sweeping the lead made agreement climb from 24% to 97% on the
worst game (`output/lead_sweep.csv`). One fixed lead of 4 s for every game
reaches 96.6% on shots (that lead is the pooled best over all ten
games, so it is in-sample too). Each check below scores the majority label
over a 2-second window of labeled frames, placed at each game's lead before
the play-by-play stamp:

| Check | Agreement | 95% interval | Events |
|---|---|---|---|
| Shots, lead tuned on the same game's shots (in-sample) | **97.6%** | 96.8% to 98.4% | 1,621 |
| Shots, lead chosen on the other nine games (held out by game) | **95.9%** | 94.7% to 97.4% | 1,627 |
| Turnovers, never used to choose a lead (held out) | **94.0%** | 91.2% to 96.8% | 232 |
| Baseline, ball-half rule: shots | 91.0% | 87.9% to 94.3% | 1,630 |
| Baseline, ball-half rule: turnovers | 81.5% | 75.6% to 87.4% | 232 |

The first row is the metric the leads were tuned on. Choosing each game's
lead from the other nine games instead (leads of 4 to 5 s,
`output/lead_logo.csv`) gives the held-out shot figure. The baseline gives
the ball to whichever team attacks the half of the court the ball is in, with
no nearest-player logic, scored with the same windows and leads
(`output/baseline_ball_half.csv`; the side each team attacks is read from
the shots, a small advantage to the baseline). Over that baseline, the
heuristic adds 6.6 points on shots (3.6 to 9.5) and 12.5 on
turnovers (7.0 to 18.0). Both sides use the leads tuned for the heuristic on
each game's own shots, so the shot gain is in-sample; the turnover gain uses
events that never chose a lead. The window gives no label to 96 of the
1,717 field-goal attempts (5.6%) and 10 of the 242 turnovers
(too few labeled frames, or an even split); counting those as misses gives
92.1% and 90.1% (`output/possession_abstentions.csv`).

What this checks, and what it does not: shots and turnovers sit inside an
established possession, where the ball handler is usually the nearest
player, the easy case. Rebounds, steals, loose balls, and transition are not
tested, and neither is a single frame's label, which is what the spacing
numbers use (they label each sampled frame on its own, with no window vote).

The per-game leads (2.5 to 6.0 s, in `output/possession_validation.csv`) are not precise measurements
of each arena's delay: in every game, agreement stays within 2 points of its
best across an unbroken band of leads at least 1 s wide (`output/lead_bands.csv`), so
per-game calibration adds about one point over the single fixed lead, in-sample.

Robustness of the constant-latency assumption: calibrating each half of each
game separately moves the chosen lead in 8 of the 20 halves, by up
to 3.5 s, and shot agreement at each half's best lead stays between
94% and 100% (`output/lead_halves.csv`). The largest shift is wider
than the 2-second label window, and nothing here tests how a single game-wide
lead scores in the halves that moved, so the assumption is approximate.

**Spacing at the moment of the shot.** With calibrated windows, <abbr title="Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.">eFG%</abbr> across
spacing quartiles reads 50.0% / 45.0% / 45.7% / 47.2% from tightest to widest. Widest minus
tightest is −2.8 points (95% interval −9.2 to +5.0),
not distinguishable from zero in this data: the data rule out a gain of more than about 5 points,
but not a loss of up to about 9. The three-point-attempt share rises at every step
(23.5% → 29.8%; widest minus tightest +6.3 points,
95% interval +0.0 to +12.2, at the edge of zero). Neither interval is
adjusted for reporting two contrasts. So in these ten games, shots taken with
wider spacing were more often threes, and no efficiency gain shows.
The quartiles are cut on the same shots, and nothing adjusts for shot type,
transition, or putbacks: shots with wider spacing are more often threes, so
shot mix alone could hide or create an efficiency difference. The instructive
part: **the uncalibrated join produced a strong "wider = better shots" gradient
(42% → 53%) that was mostly an artifact of sampling spacing in the
wrong window** (calibrated, any gain is at most about 5 points). A junior
analyst ships that chart; it survives review because it confirms what everyone
already believes. `figures/fig3_spacing_vs_efg.png` shows the calibrated
version and says so in the subtitle.
<!-- /gen:findings -->

---

<!-- gen:validation -->
## 4. Validation

### The check that matters: the NBA's tracking box score for the same games

The NBA's `BoxScorePlayerTrackV3` gives each player's distance and minutes
for these exact games, computed by the vendor from the same <abbr title="The NBA's 2013-16 optical tracking system: x,y for all ten players (plus z for the ball) at 25 frames per second.">SportVU</abbr> feed.
For the same 102 player-games (20+ live minutes, 8 games), it gives a
median of 2.13 miles in 29.7 official minutes, against this
pipeline's 2.02 miles in 28.3 live minutes: a median
distance ratio of 0.97. Official minutes are game-clock time (they sum
to 480 in every regulation game, ten players times 48 minutes), so the gap is
not dead-ball time. It is missing frames: the pipeline counts only clock time
that has tracking frames, and each game's minute ratio tracks its frame
coverage (`output/trackv3_games.csv`, `output/frame_coverage.csv`; see
Finding A). Distance runs about 3% short at the median for that reason, so
the 2.02-mile workload median understates a full game. Distance per minute
removes the gap: the median pace ratio over the 157 kept player-games with 5+
official minutes is 1.01, and `10_trackv3_check.py` gates every one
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
| Median distance per game | **2.02 mi** | **2.00 mi** | +0.02 |
| Median minutes per game | **28.34** | **28.05** | +0.29 |
| Median average speed | **4.23 mph** | **4.23 mph** | −0.00 |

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

The first version of this analysis reported median top speed as 24.8 ft/s. That
number is meaningless.

**76% of players' observed maximum sits within 0.5 ft/s of the 25 ft/s glitch
filter.** The statistic was measuring the threshold, not the athlete. Optical
tracking produces occasional single-frame position jumps, and a maximum over ~40,000
frames usually ends up at the filter: it does for 76% of the 102 player-games with
20+ live minutes, and 66% of all 167 kept player-games.

Top speed is therefore **not reported as a finding**. The 95th percentile
(14.8 ft/s) is stable across players and games and is used instead. `max_speed`
stays in the output CSV, flagged as diagnostic only.

The general lesson: **an extreme-value statistic on noisy sensor data measures the
noise.** Ranking players by tracked top speed would have produced a leaderboard of
whoever got the worst camera frame.
<!-- /gen:validation -->

---

<!-- gen:limitations -->
## 5. Limitations

1. **The data is 2015-16.** Ten seasons stale, pre-dating the pace-and-space peak.
   Nothing here should be read as describing current NBA basketball. This study
   found no public raw tracking for any later season.
2. **Ten games, early January 2016.** Chosen deterministically (alphabetically first
   in the archive) for reproducibility. Not a random sample of the season, so
   team-level numbers are not league-representative, and the per-game clock
   offsets describe these ten arenas only. Two of the ten miss too much of
   their game clock and are left out of the workload numbers; 7 of the other
   8 also miss some clock, so their distances understate a full game (see
   Finding A).
3. **Possession is a heuristic.** Its 2-second window vote agrees with the
   play-by-play on 97.6% of shots in-sample (the leads were tuned on those
   shots), 95.9% with each game's lead chosen on the other nine games, and
   94.0% on turnovers, which never chose a lead; a ball-half rule with no
   nearest-player logic scores 91.0% and 81.5% (see Finding C). These
   events sit inside established possessions. Loose balls, steals, contested
   rebounds, transition, and single-frame labels are not tested, and the
   latency calibration assumes the offset is constant within a game.
4. **Spacing is convex hull area only.** It treats a well-spaced five-out set and a
   set with one player stranded in a corner as similar if the hulls match. It says
   nothing about whether the spacing was *useful*: no defender positions, no
   shot-quality outcome.
5. **Shot-outcome join**, now done (Finding C): spacing-at-shot vs <abbr title="Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.">eFG%</abbr>, with
   the clock-latency artifact documented. Ten games is a small sample for it:
   the widest-minus-tightest <abbr title="Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.">eFG%</abbr> difference has a 95% interval of
   −9.2 to +5.0 points, which rules out a large gain in this
   data, not a loss, and not a small gain. Nothing adjusts for shot type.
6. **Listed positions come from the game log**, not from where players actually
   stood.
<!-- /gen:limitations -->

---

## 6. What this does and does not demonstrate

**Does:** handling genuinely large spatiotemporal data (the frame and position
counts at the top), finding and removing a structural frame-duplication trap,
computational geometry per frame, checking distance against the NBA's own box
score for the same games, discarding a statistic that turned out to measure
sensor noise, a cross-source join (tracking ↔ play-by-play) including
per-game clock-latency calibration, and a possession-heuristic accuracy
estimate at shots and turnovers, held out by game and by event type, beside a
trivial baseline.

**Does not:** defender-distance shot quality, player tracking through occlusion,
possession accuracy on rebounds, steals, loose balls, or transition, or any
work on a current-season feed (none is public).

<!-- gen:modern -->
## 7. Modern coverage: the aggregate half is current

The raw-frames half of this study is frozen in 2015-16 because the league
has published no raw tracking since. The aggregate half is not frozen.
`python/07_modern_aggregates.py` harvests
`LeagueDashPtStats(pt_measure_type="SpeedDistance")` for every season of
the tracking era, 2013-14 through 2025-26, at both player and team level,
and gates itself the family way: the player table's league totals must
reconcile with the independently queried team table, every season
(observed agreement ~1e-5; `output/modern_validation.csv`).

The longitudinal read (`output/modern_movement_trend.csv`,
`figures/fig4_modern_movement.html`): teams now cover about 18.0 to 18.3
miles per game, up from 16.9 in 2013-14. The raw-frames season analyzed
above (2015-16, 16.98) sits at the low end of the modern range, roughly 6%
below current movement volume. 2025-26 posts the fastest minutes-weighted
average speed of the tracking era (4.32 mph). Context worth carrying into
any workload claim built on the 2015-16 sample.
<!-- /gen:modern -->

## 8. Planned next: pseudo-tracking from broadcast video

Raw tracking stops at 2015-16, but computer-vision datasets built from
NBA broadcast footage now exist and are current: Basketball-51 (event
classification clips), NSVA (clips paired with play-by-play text),
SportsMOT (multi-object tracking with player bounding boxes in image
coordinates), and DeepSportRadar (player segmentation, re-identification,
ball localization, and camera calibration tasks). None of them are
tracking output. They are video plus annotations, which is precisely what
makes them the right basis for the next study planned for this family:

- **Question.** How close can broadcast-derived pseudo-tracking get to
  real tracking, and which analytics survive the gap?
- **Design.** SportsMOT boxes + DeepSportRadar camera calibration to
  project detections into court coordinates; quantify the error
  distribution; then re-run this study's spacing analysis on
  pseudo-tracking and report which conclusions hold.
- **Gates, same discipline as here.** Reconcile derived distance-covered
  against `LeagueDashPtStats` for the same games; hold out an annotation
  type the calibration never saw, mirroring the shots-then-turnovers
  protocol above.
- **Status.** Planned as the next build. The vision pipeline is real
  engineering with its own failure modes, and the analytics value is in
  quantifying what the public can and cannot reconstruct, so it gets the
  same treatment as every study here: designed first, gated when built.

The data landscape for all of this is cataloged in the family's
public-data-availability survey.
