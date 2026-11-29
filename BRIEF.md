# One finding, three audiences: raw tracking (SportVU)

Same analysis, three registers. Numbers from `output/`.

---

## For the performance staff (one minute)

From 25-frames-per-second camera data across 10 games:

- A rotation player covers about **2 miles per game while the clock is
  running**, at an average moving speed around 4.2 mph, matching the NBA's
  own tracking numbers for the same games, which checks the distance
  processing (not the possession or spacing numbers, which are checked
  against the play-by-play).
- Don't trust "top speed" leaderboards from tracking data. The cameras
  occasionally glitch a player's position between frames, and a maximum over
  40,000 frames will always find the glitch. We use the 95th-percentile speed
  instead (~10 mph); it's stable from game to game.
- Offensive spacing: the five offensive players typically occupy about
  **530 sq ft, roughly a fifth of the half court**. Wider setups shift the
  shot mix toward threes; in these 10 games they did *not* clearly produce
  more efficient shots. Ten games is a small sample. Treat that as "no large
  gain," not "no effect": a loss of several points is not ruled out.

## For analytics peers

686,381 de-duplicated frames, 7.5M position rows (raw archive re-reports overlapping windows per
event: 3.07× duplication measured, the classic trap in this dataset).
Clock-derived dt so distance counts live play only; 25 ft/s glitch filter;
external validation against `LeagueDashPtStats` medians (2.02 vs 2.00 mi,
leaving out the two games whose frames miss part of the clock; corrected
October 19, 2026).
New in this pass: a calibrated join to play-by-play. Pbp event clocks trail
the tracking clock by **several seconds**; naive joining gives 67%
possession-heuristic agreement (one game below coin-flip), one fixed 4 s
offset gives 96.6%, and per-game calibration gives **97.6%** on shots
in-sample, **95.9%** with each game's offset chosen on the other nine games,
and **94.0%** on held-out turnovers, against 91.0% / 81.5% for a trivial
ball-half rule. Only events inside established possessions are tested. The per-game offsets are loosely pinned, so they are
not reported as measured latencies.
The uncalibrated join also manufactures a strong spurious spacing→eFG
gradient (42→53%); calibrated, there is no clear eFG gradient (widest minus
tightest −2.8 points, 95% interval by game bootstrap −9.2 to +5.0) while 3PA share
rises with spacing. Caveats: 2015-16 data (nothing newer is public), 10 games,
convex-hull spacing only, no defender positioning.

## For the executive summary (three bullets)

- We process raw NBA tracking data at scale and reproduce the league's own
  published numbers before reporting anything of our own.
- Two silent data traps found and neutralized: 3× frame duplication, and a
  several-second clock misalignment that fabricates plausible-looking
  findings if unhandled.
- Possession labels from raw coordinates agree with play-by-play on 94% to
  96% of held-out shots and turnovers in ten games, against 81% to 91% for a
  trivial rule: a tested building block for possession-level tracking work,
  so far only inside established possessions.
