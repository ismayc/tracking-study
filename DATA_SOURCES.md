# Data sources

One row per dataset, then the outside facts the README and story state.
A license cell is quoted from the source's own page or marked
"unverified" with the reason. Added December 25, 2026 after the second
outside review; license checks were made that day with the GitHub API
(`gh api repos/<owner>/<repo> --jq .license`).

## Datasets

| Dataset | URL | License | In git here | Retrieved | Local path |
|---|---|---|---|---|---|
| Raw SportVU game logs, 2015-16 (primary mirror, 636 games as 7z) | https://github.com/linouk23/NBA-Player-Movements | none: the repository declares no license (GitHub API returns null); terms unverified | yes: the parsed, de-duplicated frames for the ten games | by July 25, 2026 (first commit of `data/moments/`) | `data/moments/*.parquet` |
| Raw SportVU game logs, upstream archive | https://github.com/neilmj/BasketballData | none: the repository declares no license (GitHub API returns null); terms unverified | no (named for provenance) | not downloaded | none |
| Raw SportVU game logs, backup mirror | https://github.com/sealneaward/nba-movement-data | MIT License (GitHub API, `spdx_id: MIT`); whether the mirror's owner could license the NBA's data is unverified | no (named for provenance) | not downloaded | none |
| `PlayByPlayV3` for the ten games (nba_api) | https://stats.nba.com/stats/playbyplayv3 | NBA.com terms of use: unverified | yes | by July 25, 2026 (first commit of `data/pbp/`) | `data/pbp/` |
| `BoxScorePlayerTrackV3` for the ten games (nba_api), frozen copy | https://stats.nba.com/stats/boxscoreplayertrackv3 | NBA.com terms of use: unverified | yes | October 19, 2026 | `data/nba_trackv3_boxscore_2015-16_10games.csv` |
| `LeagueDashPtStats` (SpeedDistance), 2013-14 through 2025-26 (nba_api) | https://stats.nba.com/stats/leaguedashptstats | NBA.com terms of use: unverified | yes | see `python/07_modern_aggregates.py` | `data/modern_speeddistance/`, `data/official_speeddistance_medians.parquet` |

## Outside facts (context, not data)

No number in any output comes from these. Each row says where it is
stated and what supports it. "Unverified" means no source page was
retrieved; the sentence that uses it is softened to match.

| Fact | Used in | Source | Status |
|---|---|---|---|
| SportVU was installed in every NBA arena as of the 2013-14 season, as a six-camera setup | README section 1; `python/01_download_sportvu.py` | Engadget, "New NBA stats deal will put motion tracking cameras in every arena," September 7, 2013, https://www.engadget.com/2013-09-07-nba-stats-llc-motion-tracking-sportvu.html (retrieved December 25, 2026): "every NBA arena will have a six-camera setup," "As of the 2013-14 season" | verified (press report) |
| The 2015-16 logs hold 25 frames per second | README, story | the frames themselves: `output/frame_coverage.csv` counts distinct clock values against 25 per second of running clock | verified (from the data) |
| Second Spectrum began league-wide tracking in 2017-18, replacing SportVU | README section 1 | Wikipedia, "Player tracking (National Basketball Association)," https://en.wikipedia.org/wiki/Player_tracking_(National_Basketball_Association) (retrieved December 25, 2026), which cites the NBA.com announcement of September 22, 2016 | verified (secondary; the NBA.com page itself was not retrieved) |
| Hawk-Eye tracking began with the 2023-24 season, with 12 cameras per arena capturing 29 points on each player's body; Second Spectrum kept its League Pass and team analytics roles | README section 1 | Sports Video Group, "NBA Taps Sony's Hawk-Eye for Data-Tracking Beginning With 2023-24 Season," March 9, 2023, https://www.sportsvideo.org/2023/03/09/nba-taps-sonys-hawk-eye-for-data-tracking-beginning-with-2023-24-season (retrieved December 25, 2026) | verified (trade press) |
| Second Spectrum's cameras update at 25 frames per second | README section 1 | the Wikipedia page above, Technology section (no inline citation) | unverified (secondary, uncited) |
| Hawk-Eye's frame rate | was in README section 1 ("60 Hz") | none found | unverified; removed from the README |
| The NBA stopped public access to the movement data | README section 1; story; `python/01_download_sportvu.py` | the backup mirror's README: "Ever since the nba stopped public access of their movement data" | verified only as the mirror owner's statement |
| The logs were served from stats.nba.com, and only during 2015-16 | no longer stated (removed from the README and `python/01_download_sportvu.py`) | none retrieved | unverified |
| Second Spectrum and Hawk-Eye raw feeds go only to teams and licensees, and no raw tracking for a later season is public | README section 1; story | the family's `hub/docs/public-data-availability.md`, which cites the Wikipedia page above; no primary source | unverified; the story says "this study found none" rather than "the NBA has released none" |
