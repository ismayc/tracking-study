# Unit tests for R/functions.R: the same cases as tests/python/test_tracking.py,
# plus the label window and the quantile rule the reconcile gate depends on.

moments <- function(rows) {
  bind_rows(rows) |>
    mutate(period = as.integer(period), team_id = as.integer(team_id),
           player_id = as.integer(player_id))
}

test_that("hull area of a unit square with an interior point is 1", {
  expect_equal(hull_area(c(0, 1, 1, 0, 0.5), c(0, 0, 1, 1, 0.5)), 1)
})

test_that("collinear points have no hull area", {
  expect_true(is.na(hull_area(c(0, 1, 2), c(0, 1, 2))))
})

test_that("workload keeps live steps and drops glitches and stopped clock", {
  clocks <- c(720, 719.96, 719.92, 719.88, 719.84, 718.84)
  xs <- c(0, 0.8, 1.6, 2.4, 52.4, 53.2)
  mom <- moments(list(tibble(period = 1, game_clock = clocks, entity = "player",
                             team_id = 1, player_id = 1, x = xs, y = 0, z = 0)))
  w <- player_workload(mom, tibble(player_id = 1L, player = "Test Player"))
  expect_equal(w$dist_ft, 2.4)
  expect_equal(w$live_seconds, 0.12)
  expect_lte(w$max_speed, MAX_SPEED_FTS)
})

test_that("possession is the nearest player's team, with the ball low", {
  frame <- function(clock, ball_z, near_team) {
    tibble(period = 1, game_clock = clock, entity = c("ball", "player", "player"),
           team_id = c(-1, near_team, 99), player_id = c(-1, 1, 2),
           x = c(10, 11, 20), y = 10, z = c(ball_z, 0, 0))
  }
  poss <- possession_frames(moments(list(frame(720, 5, 7), frame(719, 12, 7))))
  expect_equal(nrow(poss), 1)
  expect_equal(poss$off_team_id, 7L)
  expect_equal(poss$handler_dist, 1)
})

test_that("possession frames come back in game order", {
  rows <- lapply(c(700, 710, 705), function(clock) {
    tibble(period = 1, game_clock = clock, entity = c("ball", "player"),
           team_id = c(-1, 7), player_id = c(-1, 1), x = c(0, 1), y = 0, z = c(5, 0))
  })
  expect_equal(possession_frames(moments(rows))$game_clock, c(710, 705, 700))
})

test_that("window label: majority, too few frames, and an even split", {
  poss <- tibble(period = 1L, game_clock = seq(710, 700, by = -0.5),
                 off_team_id = c(rep(1L, 12), rep(2L, 9)))
  # window [705, 707]: five frames, all team 1
  expect_equal(window_labels(poss, 1L, 705, 0)$label, 1L)
  # window [699, 701]: three frames, fewer than MIN_FRAMES
  expect_true(is.na(window_labels(poss, 1L, 699, 0)$label))
  # window [1.5, 3.5]: three frames per team, an even split
  even <- tibble(period = 1L, game_clock = c(3.5, 3, 2.5, 2.25, 2, 1.5),
                 off_team_id = c(1L, 1L, 1L, 2L, 2L, 2L))
  lab <- window_labels(even, 1L, 1.5, 0)
  expect_true(is.na(lab$label))
  expect_true(lab$tied)
})

test_that("q_nearest matches polars' nearest rule (a half rounds up)", {
  expect_equal(q_nearest(0:3, 0.5), 2)
  expect_equal(q_nearest(0:3, 0.75), 2)
  expect_equal(q_nearest(0:6, 0.25), 2)
  expect_equal(q_nearest(0:10, 0.75), 8)
})
