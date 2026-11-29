# Every per-frame stage of the study, in R, from the committed inputs:
# data/moments/*.parquet (de-duplicated frames), data/pbp/*.parquet, and
# data/rosters/*.parquet. Writes output/*_r.csv; python/15_reconcile.py
# compares each with its Python twin.
#
# Run from the repo root: Rscript R/01_frames.R

args <- commandArgs(trailingOnly = FALSE)
here <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", args, value = TRUE)[1])))
source(file.path(here, "functions.R"))
root <- normalizePath(file.path(here, ".."))
out <- file.path(root, "output")

games <- sort(list.files(file.path(root, "data", "moments"), pattern = "\\.parquet$",
                         full.names = TRUE))
stopifnot(length(games) > 0)

res <- map(games, function(path) {
  g <- game_name(path)
  mom <- read_moments(path)
  roster <- read_roster(file.path(root, "data", "rosters", basename(path)))
  pbp <- read_pbp(file.path(root, "data", "pbp", basename(path)))

  cov <- frame_coverage(mom, g)
  poss <- possession_frames(mom)
  hulls <- offense_hulls(mom, poss)
  sweep <- lead_sweep(poss, pbp, g)
  best <- best_of(sweep)
  lead <- best$lead_s
  fga <- fga_events(pbp)
  tov <- to_events(pbp)
  ta <- agreement(poss, tov, lead)
  cal_shots <- shots_at_lead(hulls, pbp, lead, g)
  message(sprintf("  %s: lead %.1f s, shots %d/%d, turnovers %d/%d", g, lead,
                  best$shots_agree, best$shots_checked, ta$agree, ta$checked))
  list(
    game = g,
    workload = player_workload(mom, roster) |> mutate(game = g),
    spacing = spacing_by_frame(mom, poss) |> mutate(game = g),
    coverage = cov,
    coverage_pass = coverage_passes(cov),
    counts = frame_counts(mom, g),
    sweep = sweep,
    validation = tibble(game = g, calibrated_lead_s = lead,
                        fga_checked = best$shots_checked, fga_agree = best$shots_agree,
                        fga_rate = best$shots_agree / best$shots_checked,
                        to_checked = ta$checked, to_agree = ta$agree,
                        to_rate = ta$agree / ta$checked),
    abstentions = tibble(game = g, fga_events = nrow(fga),
                         fga_checked = best$shots_checked, to_events = nrow(tov),
                         to_checked = ta$checked),
    shots = cal_shots,
    naive_shots = shots_at_lead(hulls, pbp, NAIVE_LEAD, g),
    baseline = ball_half_baseline(mom, pbp, roster, lead, g),
    halves = lead_halves(poss, pbp, g, lead)
  )
})

collect <- function(name) bind_rows(map(res, name))

# Workload exclusions: the coverage gate must fail exactly the games the
# decision lists.
failing <- map_chr(keep(res, \(r) !r$coverage_pass), "game")
stopifnot(setequal(failing, names(WORKLOAD_EXCLUDED)))

workload <- collect("workload") |> mutate(in_workload = !game %in% names(WORKLOAD_EXCLUDED))
write_out(workload, file.path(out, "player_workload_r.csv"))
write_out(collect("spacing"), file.path(out, "spacing_frames_r.csv"))
write_out(collect("coverage"), file.path(out, "frame_coverage_r.csv"))
write_out(collect("counts"), file.path(out, "frame_counts_r.csv"))
sweep <- collect("sweep")
write_out(sweep, file.path(out, "lead_sweep_r.csv"))
write_out(collect("validation"), file.path(out, "possession_validation_r.csv"))
write_out(collect("abstentions"), file.path(out, "possession_abstentions_r.csv"))
shots <- collect("shots")
write_out(shots |> select(-team_id), file.path(out, "spacing_at_shot_r.csv"))
cal_q <- quartile_table(shots)
write_out(cal_q, file.path(out, "spacing_efg_quartiles_r.csv"))
write_out(quartile_table(collect("naive_shots")),
          file.path(out, "spacing_efg_quartiles_naive_r.csv"))
write_out(collect("baseline"), file.path(out, "baseline_ball_half_r.csv"))
write_out(collect("halves") |>
            mutate(rate = shots_agree / shots_checked,
                   shift_s = abs(best_lead_s - game_lead_s)),
          file.path(out, "lead_halves_r.csv"))
write_out(lead_pooled(sweep), file.path(out, "lead_pooled_r.csv"))
write_out(lead_bands(sweep), file.path(out, "lead_bands_r.csv"))
write_out(lead_logo(sweep), file.path(out, "lead_logo_r.csv"))

# The diagram examples come from the game whose same-clock join agrees least.
worst <- sweep |> filter(lead_s == 0) |> arrange(rate) |> slice(1) |> pull(game)
path <- games[map_chr(games, game_name) == worst]
mom <- read_moments(path)
pbp <- read_pbp(file.path(root, "data", "pbp", basename(path)))
poss <- possession_frames(mom)
hulls <- offense_hulls(mom, poss)
lead <- collect("validation") |> filter(game == worst) |> pull(calibrated_lead_s)
ex <- pick_example(mom, pbp, poss, lead)
write_out(example_rows(worst, ex, poss, lead), file.path(out, "example_shot_join_r.csv"))
targets <- c(tight = cal_q$mean_hull[1], wide = cal_q$mean_hull[nrow(cal_q)])
write_out(example_spacing(worst, mom, pbp, hulls, lead, targets),
          file.path(out, "example_spacing_frames_r.csv"))
message("wrote output/*_r.csv (per-frame stages)")
