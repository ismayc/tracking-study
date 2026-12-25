# Design notes

This file starts with the second outside review. Earlier decisions are
recorded in the README (the corrections in Finding A and Finding C) and in
the docstrings of `python/09_frame_coverage.py` and
`python/10_trackv3_check.py`.

## Second review fixes (December 25, 2026)

An outside reviewer and a verifier checked the README, story, and BRIEF
against `output/`. Each finding was checked again against the committed
tables before any edit.

1. **ERROR: the distance and minutes gap was blamed on dead-ball time.**
   Confirmed: `off_min` in `output/trackv3_games.csv` sums to 480.0 in every
   regulation game, so official minutes are game-clock time and hold no
   dead-ball time. Each game's `minute_ratio` tracks its clock coverage from
   `output/frame_coverage.csv` (NYK at CHI 0.896 against 0.899), so the gap
   is missing frames. Done: the README section 4 paragraph (generator
   `python/08_findings.py`, which now asserts the 480-minute fact), the
   story's opening section, the BRIEF performance-staff bullet, the
   `10_trackv3_check.py` docstring, and a test comment now say missing
   frames, and that the 2.02-mile median understates a full game. "Dead
   balls included" is gone from the section 4 sanity paragraph. The pace
   ratio of 1.01 is unchanged. Not done: rescaling distance by coverage, or
   making distance per minute the headline (a method change; listed for
   Chester).
2. **OVERCLAIM: the text implied the eight kept games are complete.**
   Confirmed: NYK at CHI covers 0.899 of its clock and starts a period
   22.69 s late. Done: the README Finding A correction and the story
   correction now name the rule from `09_frame_coverage.py` (85% of the game
   clock, 75% of every period, a period start within 30 s) and say the kept
   games miss up to 10% of their clock and up to 23 s at a period start.
   README Limitation 2 says the same. The README numbers come from the
   generator (thresholds read from 09 itself); the story numbers are bound
   (10% and 23 to `output/frame_coverage.csv`, the three thresholds
   allowlisted as settings).
3. **OVERCLAIM: the story did not mark 96.6% or the +6.6-point gain as
   in-sample.** Confirmed: the 4 s lead is the pooled best over the same
   shots (`output/lead_pooled.csv`), and the baseline is scored at the
   leads tuned for the heuristic. Done: the story tile, the story text, the
   BRIEF, and the README Finding C baseline paragraph now say both are
   in-sample. Not done: a held-out gain (about 4.9 points from 95.9% minus
   91.0%) was not published, because the baseline has no held-out-lead
   version and subtracting an in-sample baseline from a held-out rate mixes
   the two.
4. **METHOD: outside facts had no sources.** Done: new `DATA_SOURCES.md`
   with each dataset, its license as GitHub reports it, and each outside
   fact with a retrieved source or "unverified". Verified on December 25,
   2026: SportVU in every arena from 2013-14 with six cameras (Engadget,
   September 7, 2013), Second Spectrum league-wide from 2017-18 (Wikipedia,
   citing NBA.com), Hawk-Eye from 2023-24 with 29 points per player (Sports
   Video Group, March 9, 2023). The 25 frames per second comes from the
   frames themselves. Unverified, so softened or removed: the Hawk-Eye 60 Hz
   rate (removed), the stats.nba.com serving window (removed), and "the NBA
   has released no raw tracking since" (now "this study found none"). The
   README vendor rows now read 2017-18 to 2022-23 and 2023-24 onward, and the
   story links `DATA_SOURCES.md` in place of the unlinked provenance page.
   Found while sourcing, left for Chester: the primary mirror
   (`linouk23/NBA-Player-Movements`) and the upstream archive declare no
   license, and this public repo commits parsed frames from it
   (`data/moments/`).
5. **NIT: "nine seasons stale".** Done: "ten seasons stale" in README
   section 1 and Limitation 1 (2016-17 through 2025-26 have all finished).

### Second review fixes, round 2

A checker reviewed the round-one fixes against `output/` and found three
problems, each confirmed before any edit.

1. **Fix 2 swapped one overclaim for another.** It said all eight kept
   games miss clock and understate distance. DEN at GSW covers its full
   clock (`output/frame_coverage.csv`: 1.0066 of expected frames, no late
   period start) and its distance ratio is 1.007 (`output/trackv3_games.csv`).
   Done: README Finding A and Limitation 2 (generator, which now counts the
   short games and names the full one), the story correction, the BRIEF,
   and the `10_trackv3_check.py` docstring now say seven of the eight miss
   some clock, and DEN at GSW misses none.
2. **README Limitation 1 still stated "No public raw tracking exists for
   recent seasons" as fact.** `DATA_SOURCES.md` marks it unverified. Done:
   it now says "This study found no public raw tracking for any later
   season", the story's wording.
3. **The SportVU tooltip says 2013-16, but SportVU ran through 2016-17.**
   The tooltip text is owned by the shared glossary in
   `basketball-analysis-tools/glossary.py`, which this repo does not
   commit. Not done here: the glossary edit is listed for Chester, then a
   `glossary.py --sync` updates this README.
