# Seven and a half million positions, and the clock trap hiding inside them

Optical tracking is the richest basketball data there is: x and y for all
ten players (and z for the ball), twenty-five times a second. It is also
the least forgiving. This study works with the raw 2015-16 SportVU feed
(686,381 de-duplicated frames across ten games, 7.5 million player and ball
positions), and its most valuable
finding is not a basketball result at all. It is a data trap that would
have quietly fabricated a basketball result, and the calibration that
defused it.

<div class="tiles">
<div class="tile"><div class="label">Clock offset</div>
<div class="value">4<small> s</small></div>
<div class="sub">One offset for every game: shifting the join 4 seconds earlier lifts agreement to 96.6% (in-sample: the best single offset over the same shots).</div></div>
<div class="tile"><div class="label">Join agreement</div>
<div class="value">24% &rarr; 97%</div>
<div class="sub">The worst game, PHI at LAL: the same-clock join versus the same game at its calibrated offset.</div></div>
<div class="tile"><div class="label">The phantom gradient</div>
<div class="value">42% &rarr; 53%</div>
<div class="sub">The clean spacing-helps-shooting story the uncalibrated join invents. The calibrated chart shows no clear gain.</div></div>
<div class="tile"><div class="label">Sample</div>
<div class="value">686<small>k</small></div>
<div class="sub">De-duplicated SportVU frames across ten games, 25 per second: 7.5 million player and ball positions.</div></div>
</div>

<div class="eyebrow beat">The license to speak</div>

## First, the coordinates reproduce the league's own numbers

Start with the part that builds trust. Before asking the tracking data
anything new, the pipeline asks it something the NBA has already answered:
how far do players run? Distance covered, recomputed frame-by-frame from
raw coordinates, matches the NBA's own tracking box score for the same
games per minute played, and sits close to the
league's published season aggregates. That check comes first because the
coordinates have to be right before anything else can be. It checks
distance only: the possession label and the spacing numbers are checked
separately, against the play-by-play.

**Correction, October 19, 2026.** A per-game check against the NBA's own
tracking box score found two of the ten games missing stretches of game
clock, up to 43 seconds at the start of a period, so their players'
distances came out short. A game now stays in the workload numbers only if
its frames cover at least 85% of its game clock, every period at least 75%,
and every period starts within 30 seconds of its full clock. The other
eight games pass, and the workload numbers and this chart use them. Seven of
them still miss some clock: up to 10% of their game clock, and up to 23
seconds at the start of a period, so their distances fall short of a full
game. Only DEN at GSW has frames for its full clock. That is why the match with the box score is per minute: a game's
missing frames cut its distance and its minutes alike. The match with the
league held with or without the two games.

{{fig:fig1_distance_covered|The twelve longest live-play distances by a single player in a game, recomputed from raw frames. The chart shows no NBA reference; the check is the one described above: per minute, this distance chain matches the NBA's tracking box score for the same games.}}

<div class="eyebrow beat">The trap</div>

## The scorer's clock lies, and it lies differently every game

The interesting work begins when tracking meets play-by-play, because
that join is what turns anonymous coordinates into *possessions*: who had
the ball, which direction they were attacking, what happened next. The
simplest join matches each play-by-play event to the tracking frame with the
same game clock. On the worst of the ten games, that same-clock join agreed
with a possession-direction heuristic just 24% of the time: worse than a
coin flip, on a binary label.

{{svg:dg1_one_shot|One real made three, from the game whose same-clock join agrees least. The ball is at the top of its arc well before the play-by-play logs the shot, and by the stamp the other team has the ball. A window placed at the stamp, or one second before it, names the wrong team; the window this game's calibration chose sits inside the shooting team's possession.}}

The cause was not the heuristic. **Play-by-play clocks trail the tracking
clock by several seconds**. The likely cause is a person at the scorer's
table logging each event after it happens (an offset in the tracking feed's
own clock would look the same in this data). Either way, an uncorrected join
lands events inside the *next* possession. Moving the join earlier fixes it.
One offset of 4 seconds for every game lifts shot agreement to 96.6%, but
that offset is the best single one over all ten games' shots, so it is
in-sample too. Choosing each game's best offset on its own shots reaches 97.6% on 1,621
shot events, but that figure is in-sample: the offset was tuned on those
shots. Choosing each game's offset from the other nine games instead gives
95.9%, and the 232 turnovers, which never chose an offset, agree 94.0%.

For scale, a trivial rule that gives the ball to whichever team attacks the
half of the court it is in scores 91.0% on shots and 81.5% on turnovers, so
the nearest-player heuristic adds 6.6 points on shots and 12.5 on
turnovers. Both sides of that comparison use the offsets tuned on each
game's own shots, so the shot gain is in-sample; the turnovers never chose
an offset. Shots and turnovers both happen inside an established possession,
the easy case: rebounds, steals, loose balls, and transition are not
tested.

Those per-game offsets, 2.5 to 6.0 seconds, are not precise measurements of
each arena's delay. In every game, agreement stays within 2 points of its
best across an unbroken band of offsets at least 1 second wide, so the chosen
offset is the top of a broad stretch, not a sharp peak.

{{svg:dg2_lead_sweep|Shot agreement for every game as the window moves earlier, half a second at a time. At the stamp, agreement is below half in every game. It climbs steeply, then levels off, so each game's chosen lead (dots) is the highest point of a broad, nearly flat stretch rather than a sharp peak.}}

<div class="eyebrow beat">The payoff</div>

## In ten games, shots taken with wider spacing were more often threes, with no clear efficiency gain

Here is why that matters beyond hygiene, and why the third figure is the
one to linger on. With calibrated windows, effective field-goal percentage
across floor-spacing quartiles reads 50.0%, 45.0%, 45.7%, and 47.2% from
tightest to widest. The widest quarter minus the tightest is −2.8 points,
with a 95% interval of −9.2 to +5.0 points when whole games are resampled:
not distinguishable from zero in this data, and too wide to rule out a real
loss or a modest gain. The share of threes rises steadily (23.5% to 29.8%,
a gap of +6.3 points with an interval of +0.0 to +12.2), at the edge of zero.
Neither interval is adjusted for reporting two comparisons.
Nothing here adjusts for shot type, transition, or putbacks, and more threes
alone can move efficiency. But run the same analysis with the naive join one
second before the logged clock and you get a publication-ready "wider spacing = better
shooting" rise from 42% to 53%: **mostly an
artifact of sampling the floor at the wrong moment**. Calibrated, any gain
is at most about 5 points. A junior analyst
would have shipped it; a coaching staff might have acted on it.

Spacing here is one measured quantity: the floor area the five attackers enclose.

{{svg:dg3_spacing_court|What the spacing number measures, on two real frames from the same game: the area inside a band stretched around the five players on offense. The left frame sits near the average of the tightest quarter of shots, the right one near the widest quarter.}}

{{fig:fig3_spacing_vs_efg|Shooting efficiency by spacing quartile, with spacing measured two ways. Blue: the calibrated join, with no clear trend. Gray: the naive join, which samples the floor one second before the logged clock and shows a rise from 42% to 53% that is mostly an artifact. One figure, two joins, opposite conclusions: the argument for clock calibration in a single image.}}

{{fig:fig2_spacing_distribution|The distribution of offensive spacing, sampled at every fifth possession-labeled frame. It is right-skewed, with a long tail of much wider floor. This is the raw material behind the quartile analysis, and the context for how much spacing varies from moment to moment.}}

<div class="eyebrow beat">The modern era</div>

## Today's teams cover about 6% more ground

One more thing keeps the study connected to the present. The raw frames
stop in 2015-16, but the league still publishes vendor-computed tracking
aggregates every season. The same pipeline discipline extends to them:
thirteen seasons of official distance and speed, 2013-14 through
2025-26, harvested at player and team level. A reconciliation gate holds
the two tables together, and they agree to within four parts in a hundred
thousand in every season.

{{fig:fig4_modern_movement|How far a team runs per game, every season of the tracking era. This figure is what keeps a decade-old raw sample honest: today's teams cover about 6% more ground than in 2015-16, and 2025-26 is the fastest season on record by average speed. Any workload claim built on the raw frames needs this context, and now it is measured rather than assumed.}}

<div class="eyebrow beat">The boundary, and the lesson</div>

## Ten games can't crown a conclusion. The discipline transfers anyway.

The study's honest boundary: ten games is a workload-and-methods sample,
not a league conclusion. And 2015-16 is old data by choice of the league,
not of this study. These SportVU logs were public for a time, and this
study found no public raw tracking for any later season; the Second
Spectrum and Hawk-Eye feeds that followed go to teams and licensees. The
study's [data sources](https://github.com/ismayc/tracking-study/blob/main/DATA_SOURCES.md)
list each of these facts with its source, or mark it unverified. What transfers is the discipline: validate against published
aggregates before trusting coordinates, calibrate clocks before joining
sources, and hold out an event type the calibration never saw. The
spacing-gradient artifact is this family's standing exhibit for why.
The next study planned for this family builds on the modern
broadcast-video datasets (SportsMOT, DeepSportRadar and kin):
pseudo-tracking from footage, error-quantified against the real thing.
The design is already written (README, section 8); the build is next.

On method: every stage from the committed, de-duplicated frames onward runs
in both R and Python, each from the same committed inputs, and a reconcile
gate holds the two to the same counts, labels, and estimates. The JSON parse
and de-duplication step runs in Python only, because the raw JSON (about a
gigabyte) is not committed; R starts from its committed output.
