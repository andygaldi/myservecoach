# Phase P7h — Validation (piece 1)

## Definition of Done

| Check | How to verify |
|---|---|
| Fixtures and labels agree; mirrored left-hander reads right-handed; measuring tool correct | `scripts/verify.sh backend` (`tests/test_pro_footage.py`) |
| Left/right check passes on every pro fixture | `python tools/left_right_check.py --keypoints-dir tests/fixtures/pro_serves` |
| Measuring report | `python tools/analyze_angles.py --labels tools/pro_phase_labels.json --fixtures tests/fixtures/pro_serves --detections tests/fixtures/pro_serves_detections` |

## Step-zero report

**Source.** Public YouTube court-level practice and match footage, 1080p, 60 fps, downloaded video-only (git-ignored, `tools/calibration_data/pros/`).

**Side-on serves: none found** for Alcaraz or Shelton in the clips searched. Every usable serve is from behind the baseline. The captain chose behind-only pro calibration. Pros then give no range for the open-side rules; open-side checks keep the coach's clips. A wider search is MYSE-57.

**Serves built (behind view).**

| Pro | Handedness | Serves | Held out | Source |
|---|---|---|---|---|
| Carlos Alcaraz | right | 9 | 2 | Indian Wells 2026-03-07 practice/match clip |
| Ben Shelton | left, frames mirrored | 11 | 2 | Dec 2025 practice clip |

- The plan asked for 12 each and treats fewer than 10 usable as a stop. Alcaraz has 9, one under. Candidates rejected on viewing: three non-serves or duplicates, one far-end serve too small to label, one front view; for Shelton, three serves whose release falls before the window or whose toss was held.
- Sinner, Zverev, Fritz and Djokovic (5 each planned) are not built: wrist-peak scans of their long clips did not finish, and none was verified. Their downloads are in the git-ignored folder.
- Server identity: the captain confirmed yellow vest is Shelton (left-handed) and black shirt is Alcaraz (right-handed).
- Shelton's racket-drop labels were first placed too early (next to the trophy frame) on seven serves; the captain's review caught it and they were re-read as the frame where the racket hangs lowest behind the back, 0.2 to 0.4 s later.
- Serve type could not be told from behind footage: recorded `unknown`.

**Left/right check.** All 20 fixtures pass (0 to 1 swapped pair of about 300; toss wrist leads the hitting wrist by 0.03 to 0.70 s; Shelton's mirrored frames read right-handed). Two Shelton serves lead by only 0.03 and 0.23 s: fast hand-offs at the 1/30 s sampling.

**Measurements** (full output: evidence of this task; rerun the command above). Fit range excludes the 4 held-out serves; one-frame error is the change from reading one sampled frame early or late.

| Reading | Alcaraz | Shelton | One-frame error (median / max) |
|---|---|---|---|
| Toss arm straight at release (deg) | 149 to 176 | 137 to 175 | 7.5 / 19.9 |
| Toss arm straight at trophy (deg) | 160 to 175 | 168 to 176 | 2.1 / 7.3 |
| Toss arm from vertical at trophy (deg) | 1 to 15 | 10 to 21 | 2.4 / 9.9 |
| Hitting elbow-shoulder line at trophy (deg) | 152 to 179 | 147 to 175 | 6.6 / 19.4 |
| Left hip angle at contact (deg) | 131 to 177 | 129 to 177 | 6.2 / 17.1 |
| Candidate chest-up from behind, trunk from vertical at trophy (deg) | 2 to 25 | 0 to 17 | 1.3 / 2.9 |
| Candidate hitting wrist below shoulder at racket drop (frame height) | 0.00 to 0.08 | 0.02 to 0.04 | 0.04 / 0.06 |

- Ball offset readings at racket drop: the detector found the ball in only 1 of 20 serves, so those two rules cannot be calibrated from pro footage.
- The two pros differ most on toss arm vertical at trophy (about 6 vs 16 degrees mean), so a pooled range needs a per-pro look in piece 2.
- Labeling one frame off moves angle readings by up to 20 degrees at release, trophy elbow line and hip at contact; thresholds there should be wider than the observed pro ranges by at least that.

## Known limitations

Two pros only; far-end behind footage (server 430 to 500 px tall); no side-on pro data; Alcaraz one serve short of the plan's floor.

# Piece 2 — Recalibrated rules

## Definition of Done

| Check | How to verify |
|---|---|
| Every labeled and held-out pro serve passes the 7 fitted rules; ranges are at least as wide as the measuring error; torso-length metrics read right and old names still compute | `scripts/verify.sh backend` (`tests/test_pro_footage.py`, `tests/test_rules.py`) |
| Overlay bands and captions read torso-length cues | `scripts/verify.sh ios` (`CueOverlayGeometryTests`, `CueDeviationFormatterTests`) |
| Pro-fitted ranges reproduce | `python tools/analyze_angles.py --labels tools/pro_phase_labels.json --fixtures tests/fixtures/pro_serves --detections tests/fixtures/pro_serves_detections` |

## Changes to `rules.json`

Margin: 90th-percentile one-frame error on each side of the fitted pros' spread (18 fitted pro serves, 4 held out; the held-out serves must pass, otherwise the margin widens to the largest error). Angle bounds round outward to whole degrees and never pass 180.

| Rule (behind-server unless noted) | Was | Now | How |
|---|---|---|---|
| release toss arm straight | gte 140° | gte 122° | pro fit (error p90 15°) |
| release hand-eye height | -0.08 to 0.10 frame height | -1.62 to 0.82 torso | pro fit |
| trophy toss arm straight | gte 155° | gte 153° | pro fit |
| trophy toss arm vertical | lte 40° | lte 31° | pro fit; widened to the largest error because a held-out Shelton serve read 26.7° |
| trophy hitting elbow to torso | 35 to 110° | 0 to 106° | pro fit; the pros span 2 to 93°, so the lower bound no longer bites |
| contact shoulder angle | 80 to 125° | 70 to 180° | pro fit; the pros are more open (98 to 160°) |
| contact left hip angle | 120 to 180° | 116 to 180° | pro fit |
| ball height at racket drop | 0.20 to 0.45 | 1.71 to 3.85 torso | converted: the ball was found in 1 of 20 pro serves |
| toss left/right | ±0.03 | ±0.14 torso | converted; the captain's P7e choice stands |
| racket depth | lte 0.04 | lte 0.34 torso | converted: 3 pro serves read it (-2.3 to -0.8 torso, inside) |
| open side: hand-eye height, ball height, ball front, shoulders stacked | frame fractions | torso lengths (-0.38 to 0.95, 2.12 to 3.71, -0.23 to 0.56, -0.45 to 0.20) | converted with the open-side reference serves' torso; no open-side pro footage exists |
| open side: the other 5 rules | unchanged | unchanged | no open-side pro footage |

Conversion divides each bound by the median torso length of the clips it was fitted on at that phase (multiplied by the frame aspect for x readings): 0.133 (release), 0.117 (racket drop) from the captain's 18 behind serves; 0.105 to 0.113 from the five open-side reference serves.

## The captain's serves under the new ranges (recorded, not pinned)

18 labeled good behind-server serves, scored at the hand-labeled frames (at the frames the engine picks in brackets):

| Rule | Before | After |
|---|---|---|
| toss left/right | 13 (12) | 13 (12) |
| trophy toss arm vertical | 0 (0) | 1 (1) |
| every other behind-server rule | 0 | 0 |

The new ranges are wider on six rules and tighter only on trophy toss arm vertical, so the captain's serves are flagged only once more. The pros' footage is far-end behind clips (server 430 to 500 px tall), which makes their spread wide: the hand-eye and contact-shoulder ranges now flag almost nothing from behind.

## Where this differs from the approved plan

- The plan counted on six pros and 88 serves; piece 1 delivered 20 (9 Alcaraz, 11 Shelton), so ranges rest on two pros and 18 fitted serves.
- Nothing from the side exists, so no open-side rule was re-fitted. MYSE-57 tracks the wider footage search.
- The ball was found in 1 of 20 pro serves, so the toss rules were converted, not re-scored on pros.
- Chest up is not built (the captain's answer: behind only, the goal waits in the backlog).
- The open-side racket drop check that reads no ball is not built: no open-side racket drop data. MYSE-50 stays blocked on it.
- Published values (Kovacs and Ellenbecker 2011; Jacquier-Bret and Gorce 2024) were not consulted for direction or size.
