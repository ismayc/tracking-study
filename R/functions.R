# R implementation of the tracking study, written apart from the Python in
# python/. It reads the same committed raw inputs (data/moments,
# data/pbp, data/rosters, the frozen box score, and the cached league
# aggregates) and never reads a table that Python built. The definitions
# follow the README; python/15_reconcile.py compares the two outputs.
#
# Where R starts: data/moments/*.parquet, the de-duplicated frames that
# python/02_parse_moments.py wrote from the raw SportVU JSON. That JSON
# (about a gigabyte) is not committed, so the parse and de-duplication step
# is Python only.

suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(purrr)
  library(readr)
  library(stringr)
  library(tibble)
  library(nanoparquet)
})

# ---- constants (README "Other documented decisions") ----------------------
MAX_DT <- 0.2                 # s; a longer step means the clock stopped
MAX_SPEED_FTS <- 25           # ft/s; above this is a tracking glitch
POSSESSION_MAX_DIST <- 4      # ft from the ball to the nearest player
POSSESSION_MAX_BALL_Z <- 10   # ft; a higher ball is a shot or a lob
SPACING_SUBSAMPLE <- 5        # every 5th labeled frame for the spacing survey
LEAD_GRID <- seq(0, 8, by = 0.5)
LOOKBACK_S <- 2               # label window length, s
MIN_FRAMES <- 5               # labeled frames a window needs
NAIVE_LEAD <- 1               # s; the naive "about 1 s before the clock" join
NEAR_BEST <- 0.02             # a lead within 2 points of a game's best
HALF_COURT_X <- 47            # ft; the midcourt line
HZ <- 25
GAME_MIN <- 0.85              # frame coverage gates (README section 3A)
PERIOD_MIN <- 0.75
START_GAP_MAX <- 30
MIN_LIVE_MINUTES <- 20
FT_PER_S_TO_MPH <- 0.681818
FRAME_STEP <- 5               # example strip: every 5th frame
BEFORE_S <- 9
AFTER_S <- 1
MIN_ARC_Z <- 12
MAX_ARC_S <- 2

# Games left out of workload by decision (October 19, 2026), with the reason.
# The coverage gate below must fail exactly these games.
WORKLOAD_EXCLUDED <- c(
  "01.02.2016.DET.at.IND" = "33.5 s missing at a period start; workloads understated",
  "01.02.2016.HOU.at.SAS" = "coverage 0.781, a period at 0.699; workloads understated"
)

# polars' default quantile ("nearest", a half rounds up), which the Python
# uses for the 95th-percentile speed, the IQR, and the quartile cut points.
q_nearest <- function(x, q) {
  x <- sort(x)
  x[floor((length(x) - 1) * q + 0.5) + 1]
}

# ---- inputs -----------------------------------------------------------------
read_moments <- function(path) {
  read_parquet(path) |>
    as_tibble() |>
    mutate(period = as.integer(period), team_id = as.integer(team_id),
           player_id = as.integer(player_id))
}

read_roster <- function(path) {
  read_parquet(path) |>
    as_tibble() |>
    mutate(team_id = as.integer(team_id), player_id = as.integer(player_id))
}

# Play-by-play with the clock as seconds left in the period.
read_pbp <- function(path) {
  read_parquet(path) |>
    as_tibble() |>
    mutate(
      mins = as.numeric(str_match(clock, "PT(\\d+)M")[, 2]),
      secs = as.numeric(str_match(clock, "M([\\d.]+)S")[, 2]),
      secs_left = mins * 60 + secs,
      period = as.integer(period),
      team_id = as.integer(teamId),
      is_fga = isFieldGoal == "1",
      made = shotResult == "Made",
      shot_value = suppressWarnings(as.numeric(shotValue)),
      is_turnover = actionType == "Turnover"
    ) |>
    filter(!is.na(secs_left))
}

# CSV output with missing values as empty cells, as polars writes them.
write_out <- function(df, path) write_csv(df, path, na = "")

game_name <- function(path) sub("\\.parquet$", "", basename(path))

# ---- A. workload ------------------------------------------------------------
# Distance and speed per player during live play: the time step comes from
# the game clock, so stopped-clock frames (dt = 0) drop out.
player_workload <- function(mom, roster) {
  mom |>
    filter(entity == "player") |>
    arrange(player_id, period, desc(game_clock)) |>
    group_by(player_id, period) |>
    mutate(dt = lag(game_clock) - game_clock,
           dx = x - lag(x),
           dy = y - lag(y)) |>
    ungroup() |>
    filter(!is.na(dt), !is.na(dx), !is.na(dy), dt > 0, dt <= MAX_DT) |>
    mutate(dist = sqrt(dx^2 + dy^2), speed = dist / dt) |>
    filter(speed <= MAX_SPEED_FTS) |>
    group_by(player_id) |>
    summarise(live_seconds = sum(dt), dist_ft = sum(dist),
              mean_speed = mean(speed), p95_speed = q_nearest(speed, 0.95),
              max_speed = max(speed), frames = n(), .groups = "drop") |>
    mutate(dist_miles = dist_ft / 5280, live_minutes = live_seconds / 60) |>
    left_join(roster, by = "player_id")
}

# ---- B. possession and spacing ----------------------------------------------
# Each frame's offense: the team of the player nearest the ball, when that
# player is within 4 ft and the ball is below 10 ft. Game order: period
# ascending, clock descending.
possession_frames <- function(mom) {
  ball <- mom |>
    filter(entity == "ball") |>
    distinct(period, game_clock, .keep_all = TRUE) |>
    select(period, game_clock, bx = x, by = y, bz = z)
  mom |>
    filter(entity == "player") |>
    inner_join(ball, by = c("period", "game_clock")) |>
    filter(bz <= POSSESSION_MAX_BALL_Z) |>
    mutate(ball_dist = sqrt((x - bx)^2 + (y - by)^2)) |>
    group_by(period, game_clock) |>
    slice_min(ball_dist, n = 1, with_ties = FALSE) |>
    ungroup() |>
    filter(ball_dist <= POSSESSION_MAX_DIST) |>
    select(period, game_clock, off_team_id = team_id, handler_dist = ball_dist) |>
    arrange(period, desc(game_clock))
}

# Area of the convex hull of a point set (shoelace over chull's vertices);
# NA for fewer than three points or a degenerate (zero-area) set.
hull_area <- function(x, y) {
  if (length(x) < 3) return(NA_real_)
  h <- chull(x, y)
  if (length(h) < 3) return(NA_real_)
  hx <- x[h]
  hy <- y[h]
  a <- abs(sum(hx * c(hy[-1], hy[1]) - c(hx[-1], hx[1]) * hy)) / 2
  if (a > 0) a else NA_real_
}

# Offensive hull area for the given labeled frames: exactly five offensive
# players on the floor, else the frame is skipped.
offense_hulls <- function(mom, frames) {
  mom |>
    filter(entity == "player") |>
    inner_join(frames, by = c("period", "game_clock")) |>
    filter(team_id == off_team_id) |>
    group_by(period, game_clock, team_id) |>
    filter(n() == 5) |>
    summarise(hull_area = hull_area(x, y), .groups = "drop") |>
    filter(!is.na(hull_area))
}

spacing_by_frame <- function(mom, poss) {
  keys <- poss |> filter((row_number() - 1) %% SPACING_SUBSAMPLE == 0)
  offense_hulls(mom, keys)
}

# ---- the label window, vectorized over events -------------------------------
# For each event (period, clock): the frames of `tab` in the same period with
# clock in [clock + lead, clock + lead + LOOKBACK_S]. Returns, per event, the
# row range (lo_i, hi_i) into `tab` sorted by (period, clock ascending), so
# callers can count or average over it.
window_rows <- function(tab, period, clock, lead) {
  tab <- tab |> arrange(period, game_clock)
  lo <- clock + lead
  hi <- clock + lead + LOOKBACK_S
  first <- integer(length(period))
  last <- integer(length(period))
  for (p in unique(period)) {
    idx <- which(tab$period == p)
    sel <- which(period == p)
    if (!length(idx)) {
      first[sel] <- 1L
      last[sel] <- 0L
      next
    }
    v <- tab$game_clock[idx]
    n_below <- findInterval(lo[sel], v, left.open = TRUE)  # clocks < lo
    n_upto <- findInterval(hi[sel], v)                     # clocks <= hi
    first[sel] <- idx[1] + n_below
    last[sel] <- idx[1] + n_upto - 1L
  }
  list(tab = tab, first = first, last = last)
}

# The majority label over each event's window: NA when the window holds
# fewer than MIN_FRAMES labeled frames or splits evenly between the teams.
# `tied` marks the windows left unlabeled by an even split.
window_labels <- function(poss, period, clock, lead) {
  w <- window_rows(poss, period, clock, lead)
  teams <- sort(unique(w$tab$off_team_id))
  n <- pmax(w$last - w$first + 1L, 0L)
  counts <- sapply(teams, function(t) {
    cs <- c(0L, cumsum(w$tab$off_team_id == t))
    ifelse(n > 0, cs[pmax(w$last, 0L) + 1L] - cs[w$first], 0L)
  })
  counts <- matrix(counts, nrow = length(period))
  label <- rep(NA_integer_, length(period))
  tied <- rep(FALSE, length(period))
  for (i in seq_along(period)) {
    if (n[i] < MIN_FRAMES) next
    ord <- order(-counts[i, ], teams)
    if (length(teams) > 1 && sum(counts[i, ] > 0) > 1 &&
        counts[i, ord[1]] == counts[i, ord[2]]) {
      tied[i] <- TRUE
      next
    }
    label[i] <- teams[ord[1]]
  }
  list(label = label, tied = tied)
}

# Mean offensive hull of the shooting team over each event's window, when
# the window holds at least MIN_FRAMES hull frames.
window_hull_means <- function(hulls, period, clock, team, lead) {
  out <- rep(NA_real_, length(period))
  for (t in unique(team)) {
    sel <- which(team == t)
    w <- window_rows(hulls |> filter(team_id == t), period[sel], clock[sel], lead)
    n <- w$last - w$first + 1L
    out[sel] <- map2_dbl(w$first, w$last, function(a, b) {
      if (b - a + 1L >= MIN_FRAMES) mean(w$tab$hull_area[a:b]) else NA_real_
    })
  }
  out
}

# ---- the play-by-play join ----------------------------------------------------
fga_events <- function(pbp) pbp |> filter(is_fga, team_id != 0)
to_events <- function(pbp) pbp |> filter(is_turnover, team_id != 0)

agreement <- function(poss, ev, lead) {
  lab <- window_labels(poss, ev$period, ev$secs_left, lead)
  ok <- !is.na(lab$label)
  tibble(checked = sum(ok), agree = sum(lab$label[ok] == ev$team_id[ok]),
         tied = sum(lab$tied))
}

lead_sweep <- function(poss, pbp, game) {
  ev <- fga_events(pbp)
  map_dfr(LEAD_GRID, function(lead) {
    a <- agreement(poss, ev, lead)
    tibble(game = game, lead_s = lead, shots_checked = a$checked,
           shots_agree = a$agree, tied_windows = a$tied,
           rate = if (a$checked > 0) a$agree / a$checked else NA_real_)
  })
}

# The lead with the highest shot agreement; the smallest lead on a tie.
best_of <- function(sweep) {
  r <- ifelse(is.na(sweep$rate), 0, sweep$rate)
  sweep[which.max(r), ]
}

shots_at_lead <- function(hulls, pbp, lead, game) {
  ev <- fga_events(pbp)
  ev |>
    mutate(hull_area = window_hull_means(hulls, period, secs_left, team_id, lead)) |>
    filter(!is.na(hull_area)) |>
    transmute(game = game, period, secs_left, hull_area, made,
              shot_value = coalesce(shot_value, 0), team_id)
}

# eFG% by spacing quartile, cut points over all joined shots.
quartile_table <- function(shots) {
  cuts <- map_dbl(c(0.25, 0.5, 0.75), \(q) q_nearest(shots$hull_area, q))
  shots |>
    mutate(quartile = case_when(hull_area <= cuts[1] ~ "Q1 (tightest)",
                                hull_area <= cuts[2] ~ "Q2",
                                hull_area <= cuts[3] ~ "Q3",
                                TRUE ~ "Q4 (widest)")) |>
    group_by(quartile) |>
    summarise(n = n(), mean_hull = mean(hull_area),
              efg = (sum(made) + 0.5 * sum(made & shot_value == 3)) / n(),
              share_3pt = mean(shot_value == 3), .groups = "drop") |>
    arrange(mean_hull)
}

# ---- frame coverage and size ----------------------------------------------------
frame_coverage <- function(mom, game) {
  mom |>
    group_by(period) |>
    summarise(distinct = n_distinct(game_clock), first_clock = max(game_clock),
              .groups = "drop") |>
    mutate(game = game, length = if_else(period <= 4, 720, 300),
           expected = length * HZ, start_gap = length - first_clock,
           coverage = distinct / expected) |>
    select(game, period, length, expected, distinct, coverage, first_clock, start_gap)
}

coverage_passes <- function(per) {
  game_cov <- sum(per$distinct) / sum(per$expected)
  game_cov >= GAME_MIN && min(per$coverage) >= PERIOD_MIN &&
    max(per$start_gap) <= START_GAP_MAX
}

frame_counts <- function(mom, game) {
  tibble(game = game,
         frames = nrow(distinct(mom, period, game_clock)),
         position_rows = nrow(mom),
         player_rows = sum(mom$entity == "player"),
         ball_rows = sum(mom$entity == "ball"))
}

# ---- the ball-half baseline -------------------------------------------------------
# Each frame goes to the team attacking the half the ball is in. Which half
# each team attacks is one bit per period, read from the ball's mean x in
# the windows of that period's shots.
ball_half_baseline <- function(mom, pbp, roster, lead, game) {
  ball <- mom |>
    filter(entity == "ball") |>
    distinct(period, game_clock, .keep_all = TRUE) |>
    select(period, game_clock, x)
  home <- roster$team_id[roster$side == "home"][1]
  away <- setdiff(unique(roster$team_id), home)[1]
  shots <- fga_events(pbp)
  w <- window_rows(ball, shots$period, shots$secs_left, lead)
  side <- shots |>
    mutate(n = w$last - w$first + 1L,
           mean_x = map2_dbl(w$first, w$last,
                             \(a, b) if (b >= a) mean(w$tab$x[a:b]) else NA_real_),
           s = if_else(team_id == home, 1, -1)) |>
    filter(n > 0) |>
    group_by(period) |>
    summarise(home_right = median(s * (mean_x - HALF_COURT_X)) > 0, .groups = "drop")

  score <- function(ev) {
    ev <- ev |> inner_join(side, by = "period")
    wr <- window_rows(ball, ev$period, ev$secs_left, lead)
    lab <- pmap_int(list(wr$first, wr$last, ev$home_right), function(a, b, hr) {
      if (b - a + 1L < MIN_FRAMES) return(NA_integer_)
      right <- if (hr) home else away
      left <- if (hr) away else home
      n_right <- sum(wr$tab$x[a:b] > HALF_COURT_X)
      n_left <- (b - a + 1L) - n_right
      if (n_right == n_left) NA_integer_ else if (n_right > n_left) right else left
    })
    ok <- !is.na(lab)
    c(checked = sum(ok), agree = sum(lab[ok] == ev$team_id[ok]))
  }
  s <- score(fga_events(pbp))
  t <- score(to_events(pbp))
  tibble(game = game, lead_s = lead, shots_checked = s[["checked"]],
         shots_agree = s[["agree"]], to_checked = t[["checked"]],
         to_agree = t[["agree"]])
}

# Lead calibrated separately in each half (periods 1-2; periods 3 and later).
lead_halves <- function(poss, pbp, game, game_lead) {
  map_dfr(c("first", "second"), function(h) {
    sub <- if (h == "first") filter(pbp, period %in% 1:2) else filter(pbp, period >= 3)
    best <- best_of(lead_sweep(poss, sub, game))
    tibble(game = game, half = h, best_lead_s = best$lead_s,
           shots_checked = best$shots_checked, shots_agree = best$shots_agree,
           game_lead_s = game_lead)
  })
}

# ---- examples drawn by the diagrams ------------------------------------------------
# The first made three where the same-clock window names the other team and
# the calibrated window names the shooter's, with one clear arc and an
# unbroken possession on each side of it (python/11_join_diagnostics.py).
pick_example <- function(mom, pbp, poss, lead) {
  ball <- mom |>
    filter(entity == "ball") |>
    distinct(period, game_clock, .keep_all = TRUE)
  cand <- pbp |> filter(is_fga, made, shot_value == 3, team_id != 0)
  at_stamp <- window_labels(poss, cand$period, cand$secs_left, 0)$label
  cal <- window_labels(poss, cand$period, cand$secs_left, lead)$label
  for (i in seq_len(nrow(cand))) {
    ev <- cand[i, ]
    if (is.na(at_stamp[i]) || at_stamp[i] == ev$team_id ||
        is.na(cal[i]) || cal[i] != ev$team_id) next
    s0 <- ev$secs_left
    arc <- ball |>
      filter(period == ev$period, game_clock >= s0 - AFTER_S,
             game_clock <= s0 + BEFORE_S) |>
      arrange(desc(game_clock))
    if (!nrow(arc) || max(arc$z) < MIN_ARC_Z) next
    if (nrow(arc) > 1 && max(abs(diff(arc$game_clock))) > MAX_DT) next
    air <- arc$game_clock[arc$z >= MIN_ARC_Z]
    up <- max(air)
    down <- min(air)
    if (up - down > MAX_ARC_S || up < s0) next
    lab <- poss |>
      filter(period == ev$period, game_clock >= s0 - AFTER_S, game_clock <= s0 + BEFORE_S)
    pre <- unique(lab$off_team_id[lab$game_clock > up])
    post <- unique(lab$off_team_id[lab$game_clock < down])
    if (length(pre) == 1 && pre == ev$team_id && length(post) == 1 && post == at_stamp[i]) {
      return(list(ev = ev, ball = ball))
    }
  }
  stop("no example shot meets the rule")
}

example_rows <- function(game, ex, poss, lead) {
  ev <- ex$ev
  s0 <- ev$secs_left
  frames <- ex$ball |>
    filter(period == ev$period, game_clock >= s0 - AFTER_S, game_clock <= s0 + BEFORE_S) |>
    arrange(desc(game_clock)) |>
    filter((row_number() - 1) %% FRAME_STEP == 0) |>
    select(game_clock, z) |>
    left_join(poss |> filter(period == ev$period) |> select(game_clock, off_team_id),
              by = "game_clock") |>
    mutate(t_before_stamp = game_clock - s0, kind = "frame", game = game,
           period = ev$period)
  other <- setdiff(na.omit(unique(frames$off_team_id)), ev$team_id)
  event <- tibble(kind = "event", game = game, period = ev$period, game_clock = s0,
                  t_before_stamp = 0, z = NA_real_, off_team_id = ev$team_id,
                  shooter_team = ev$teamTricode, shooter = ev$playerName,
                  shot_value = ev$shot_value, made = ev$made,
                  shooter_team_id = ev$team_id,
                  other_team_id = if (length(other)) other[1] else NA_integer_,
                  calibrated_lead_s = lead, naive_lead_s = NAIVE_LEAD,
                  lookback_s = LOOKBACK_S)
  bind_rows(event, frames) |> select(all_of(names(event)))
}

# Two single frames: the shot whose window mean is nearest each target hull
# (the tightest and widest quartile means), then the frame in that window
# whose hull is nearest the window mean.
example_spacing <- function(game, mom, pbp, hulls, lead, targets) {
  shots <- shots_at_lead(hulls, pbp, lead, game)
  imap_dfr(targets, function(target, label) {
    s <- shots |> slice_min(abs(hull_area - target), n = 1, with_ties = FALSE)
    lo <- s$secs_left + lead
    fr <- hulls |>
      filter(period == s$period, game_clock >= lo, game_clock <= lo + LOOKBACK_S,
             team_id == s$team_id) |>
      slice_min(abs(hull_area - s$hull_area), n = 1, with_ties = FALSE)
    mom |>
      filter(period == s$period, game_clock == fr$game_clock) |>
      transmute(example = label, game = game, period = s$period,
                game_clock = fr$game_clock, stamp_secs = s$secs_left,
                offense_team_id = s$team_id, made = s$made,
                shot_value = s$shot_value, frame_hull = fr$hull_area,
                window_mean_hull = s$hull_area, entity, team_id, x, y)
  })
}

# ---- summaries from the sweep --------------------------------------------------------
lead_pooled <- function(sweep) {
  sweep |>
    group_by(lead_s) |>
    summarise(shots_checked = sum(shots_checked), shots_agree = sum(shots_agree),
              games_min_rate = min(rate), games_max_rate = max(rate),
              .groups = "drop") |>
    mutate(rate = shots_agree / shots_checked) |>
    arrange(desc(rate), lead_s) |>
    mutate(rate_rank = row_number()) |>
    arrange(lead_s)
}

lead_bands <- function(sweep) {
  best <- sweep |>
    group_by(game) |>
    arrange(desc(rate), lead_s, .by_group = TRUE) |>
    slice(1) |>
    ungroup() |>
    select(game, best_lead_s = lead_s, best_rate = rate)
  same_clock <- sweep |> filter(lead_s == 0) |> select(game, same_clock_rate = rate)
  # The band is the unbroken run of adjacent grid leads, around the best
  # lead, whose rate is within NEAR_BEST of the best; a lead below the cut
  # ends it (before November 29, 2026 it ran min to max with gaps allowed).
  sweep |>
    inner_join(best, by = "game") |>
    arrange(game, lead_s) |>
    group_by(game) |>
    mutate(near = rate >= best_rate - NEAR_BEST,
           run = cumsum(near != lag(near, default = !first(near)))) |>
    filter(run == run[lead_s == best_lead_s]) |>
    summarise(band_lo_s = min(lead_s), band_hi_s = max(lead_s), .groups = "drop") |>
    inner_join(best, by = "game") |>
    inner_join(same_clock, by = "game") |>
    mutate(band_width_s = band_hi_s - band_lo_s) |>
    select(game, same_clock_rate, best_lead_s, best_rate, band_lo_s, band_hi_s,
           band_width_s) |>
    arrange(game)
}

# Leave one game out: the pooled best lead on the other nine, scored on the
# held-out game.
lead_logo <- function(sweep) {
  map_dfr(sort(unique(sweep$game)), function(g) {
    lead <- sweep |>
      filter(game != g) |>
      group_by(lead_s) |>
      summarise(r = sum(shots_agree) / sum(shots_checked), .groups = "drop") |>
      arrange(desc(r), lead_s) |>
      slice(1) |>
      pull(lead_s)
    sweep |>
      filter(game == g, lead_s == lead) |>
      transmute(game, logo_lead_s = lead_s, shots_checked, shots_agree,
                rate = shots_agree / shots_checked)
  })
}

# ---- workload checks against the NBA's numbers --------------------------------------
trackv3_comparison <- function(workload, official) {
  workload |>
    inner_join(official, by = c("game_id", "player_id")) |>
    filter(off_min > 0) |>
    mutate(dist_ratio = dist_miles / off_dist, minute_ratio = live_minutes / off_min,
           minute_diff = live_minutes - off_min, pace_ratio = dist_ratio / minute_ratio) |>
    select(game, game_id, player_id, player, in_workload, live_minutes, off_min,
           minute_diff, minute_ratio, dist_miles, off_dist, dist_ratio, pace_ratio) |>
    arrange(game, player_id)
}

trackv3_games <- function(cmp) {
  pace <- cmp |>
    filter(off_min >= 5) |>
    group_by(game) |>
    summarise(pace_median = median(pace_ratio), .groups = "drop")
  cmp |>
    group_by(game) |>
    summarise(in_workload = first(in_workload), players = n(),
              dist_miles = sum(dist_miles), off_dist = sum(off_dist),
              live_minutes = sum(live_minutes), off_min = sum(off_min),
              .groups = "drop") |>
    mutate(dist_ratio = dist_miles / off_dist, minute_ratio = live_minutes / off_min) |>
    inner_join(pace, by = "game") |>
    arrange(game)
}

validation_vs_official <- function(workload, official_medians) {
  local <- workload |> filter(in_workload, live_minutes >= MIN_LIVE_MINUTES)
  tibble(
    metric = c("median distance per game (miles)", "median minutes per game",
               "median average speed (mph)"),
    local = c(median(local$dist_miles), median(local$live_minutes),
              median(local$mean_speed) * FT_PER_S_TO_MPH),
    official = c(official_medians$dist_miles, official_medians$minutes,
                 official_medians$avg_speed_mph),
    tolerance = c(0.15, 2, 0.25)
  ) |>
    mutate(diff = local - official,
           status = if_else(abs(diff) <= tolerance, "PASS", "FAIL")) |>
    select(metric, local, official, diff, tolerance, status)
}

# League movement per season from the cached published aggregates.
modern_trend <- function(cache_dir, seasons) {
  map_dfr(seasons, function(season) {
    p <- read_parquet(file.path(cache_dir, paste0("player_", season, ".parquet")))
    t <- read_parquet(file.path(cache_dir, paste0("team_", season, ".parquet")))
    # sums skip missing cells, as polars' do
    s <- function(v) sum(v, na.rm = TRUE)
    team_games <- s(t$GP)
    tibble(season = season, n_players = nrow(p), team_games = as.integer(team_games),
           miles_per_team_game = s(t$DIST_MILES) / team_games,
           off_miles_per_team_game = s(t$DIST_MILES_OFF) / team_games,
           def_miles_per_team_game = s(t$DIST_MILES_DEF) / team_games,
           avg_speed_mph_min_weighted = s(p$AVG_SPEED * p$MIN) / s(p$MIN),
           reconcile_rel = abs(s(p$DIST_MILES) - s(t$DIST_MILES)) / s(t$DIST_MILES))
  })
}

# ---- intervals: game-cluster percentile bootstrap ------------------------------------
efg_contrasts <- function(hull, made, value) {
  c1 <- q_nearest(hull, 0.25)
  c3 <- q_nearest(hull, 0.75)
  pts <- made * if_else(value == 3, 1.5, 1)
  lo <- hull <= c1
  hi <- hull > c3
  c(efg = mean(pts[hi]) - mean(pts[lo]),
    share = mean(value[hi] == 3) - mean(value[lo] == 3))
}

# `parts` is a list of per-game data frames; `stat` maps a data frame to a
# number. Returns the estimate on all games and the 2.5th and 97.5th
# percentiles over `draws` resamples of whole games.
cluster_boot <- function(parts, stat, draws) {
  est <- stat(bind_rows(parts))
  g <- length(parts)
  reps <- map_dbl(seq_len(draws), function(b) {
    stat(bind_rows(parts[sample.int(g, g, replace = TRUE)]))
  })
  q <- quantile(reps, c(0.025, 0.975), names = FALSE, type = 7)
  c(estimate = est, lo = q[1], hi = q[2])
}
