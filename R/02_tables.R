# R summaries built on R's own per-frame tables (output/*_r.csv from
# R/01_frames.R) and the committed raw references: the NBA tracking box
# score for the ten games, the cached league medians, and the cached
# league aggregates for 2013-14 through 2025-26. Then the R intervals.
#
# Run from the repo root, after R/01_frames.R: Rscript R/02_tables.R

args <- commandArgs(trailingOnly = FALSE)
here <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", args, value = TRUE)[1])))
source(file.path(here, "functions.R"))
root <- normalizePath(file.path(here, ".."))
out <- file.path(root, "output")
rd <- function(name, ...) read_csv(file.path(out, name), show_col_types = FALSE, ...)

DRAWS <- 4000
SEED <- 20261128

# ---- the NBA's tracking box score and season medians -----------------------------
workload <- rd("player_workload_r.csv", col_types = cols(game_id = col_character()))
official <- read_csv(file.path(root, "data", "nba_trackv3_boxscore_2015-16_10games.csv"),
                     col_types = cols(game_id = col_character()))
cmp <- trackv3_comparison(workload, official)
write_out(cmp, file.path(out, "trackv3_comparison_r.csv"))
write_out(trackv3_games(cmp), file.path(out, "trackv3_games_r.csv"))

medians <- read_parquet(file.path(root, "data", "official_speeddistance_medians.parquet"))
write_out(validation_vs_official(workload, medians),
          file.path(out, "validation_vs_official_r.csv"))

seasons <- paste0(2013:2025, "-", substr(as.character(2014:2026), 3, 4))
write_out(modern_trend(file.path(root, "data", "modern_speeddistance"), seasons),
          file.path(out, "modern_movement_trend_r.csv"))

# ---- intervals ----------------------------------------------------------------------
set.seed(SEED)
by_game <- function(df) split(df, df$game)
ratio <- function(a, n) function(d) sum(d[[a]]) / sum(d[[n]])

rows <- list()
add <- function(name, parts, stat) {
  r <- cluster_boot(parts, stat, DRAWS)
  rows[[length(rows) + 1]] <<- tibble(quantity = name, estimate = r[["estimate"]],
                                      lo = r[["lo"]], hi = r[["hi"]], unit = "game",
                                      n_units = length(parts), draws = DRAWS)
}

w <- workload |> filter(in_workload, live_minutes >= MIN_LIVE_MINUTES)
add("median_distance_miles", by_game(w), \(d) median(d$dist_miles))

s <- rd("spacing_frames_r.csv")
add("median_hull_sqft", by_game(s), \(d) median(d$hull_area))

v <- rd("possession_validation_r.csv") |>
  inner_join(rd("lead_logo_r.csv") |>
               select(game, logo_checked = shots_checked, logo_agree = shots_agree),
             by = "game") |>
  inner_join(rd("baseline_ball_half_r.csv") |>
               select(game, base_shots_checked = shots_checked,
                      base_shots_agree = shots_agree, base_to_checked = to_checked,
                      base_to_agree = to_agree),
             by = "game")
pv <- by_game(v)
add("shot_agreement_in_sample", pv, ratio("fga_agree", "fga_checked"))
add("shot_agreement_held_out_game", pv, ratio("logo_agree", "logo_checked"))
add("turnover_agreement", pv, ratio("to_agree", "to_checked"))
add("baseline_shot_agreement", pv, ratio("base_shots_agree", "base_shots_checked"))
add("baseline_turnover_agreement", pv, ratio("base_to_agree", "base_to_checked"))
add("heuristic_minus_baseline_shots", pv,
    \(d) ratio("fga_agree", "fga_checked")(d) -
      ratio("base_shots_agree", "base_shots_checked")(d))
add("heuristic_minus_baseline_turnovers", pv,
    \(d) ratio("to_agree", "to_checked")(d) - ratio("base_to_agree", "base_to_checked")(d))

sh <- rd("spacing_at_shot_r.csv") |> mutate(made = as.numeric(made))
psh <- by_game(sh)
add("efg_widest_minus_tightest", psh,
    \(d) efg_contrasts(d$hull_area, d$made, d$shot_value)[["efg"]])
add("share3_widest_minus_tightest", psh,
    \(d) efg_contrasts(d$hull_area, d$made, d$shot_value)[["share"]])

write_out(bind_rows(rows), file.path(out, "intervals_r.csv"))
print(bind_rows(rows), width = Inf)
message("wrote output/*_r.csv (summaries and intervals)")
