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

Margin: 90th-percentile one-frame error on each side of the fitted pros' spread (16 fitted serves: 7 Alcaraz, 9 Shelton; 4 held out, which must pass, otherwise the margin widens to the largest error). Angle bounds round outward to whole degrees and stay within 0 to 180. The pro-fit command prints these numbers; `test_rules_json_holds_the_range_the_analysis_tool_fits_from_the_pro_serves` ties them to rules.json. Torso readings are shoulder-midpoint to hip-midpoint lengths in image-height units (`angles.torso_length`), a new ruler and not the one `phases.py` uses. Published values (Kovacs and Ellenbecker 2011; Jacquier-Bret and Gorce 2024) were not consulted: the check the plan asks for is not done.

| Behind-server rule | Old range | Pros' range (fitted) | Error median / p90 | New range | The captain's 18 serves flagged |
|---|---|---|---|---|---|
| release toss arm straight | gte 140° | Alcaraz 149 to 176, Shelton 137 to 175 | 7.5 / 15.1° | gte 122° | 0 |
| release hand-eye height | -0.08 to 0.10 frame | Alcaraz -1.31 to 0.06, Shelton -1.19 to 0.51 torso | 0.24 / 0.30 | -1.62 to 0.82 torso | 0 |
| trophy toss arm straight | gte 155° | Alcaraz 160 to 175, Shelton 168 to 176 | 2.1 / 6.3° | gte 153° | 0 |
| trophy toss arm vertical | lte 40° | Alcaraz 0.9 to 14.7, Shelton 10.1 to 20.5 | 2.4 / 5.1° | lte 31° (widened to the largest error: a held-out Shelton serve read 26.7°) | 0 before, 1 after |
| trophy elbow to torso | 35 to 110° | Alcaraz 2 to 78, Shelton 13 to 93 | 8.4 / 12.9° | 0 to 106° | 0 |
| contact shoulder angle | 80 to 125° | Alcaraz 98 to 160, Shelton 98 to 145 | 9.6 / 26.9° | 70 to 180° | 0 |
| contact left hip angle | 120 to 180° | Alcaraz 131 to 177, Shelton 129 to 177 | 6.2 / 13.0° | 116 to 180° | 0 |
| ball height at racket drop | 0.20 to 0.45 frame | no pro ball found | | 1.71 to 3.85 torso (converted) | 0 |
| toss left/right | ±0.03 frame | no pro ball found | | ±0.14 torso (converted; the P7e choice stands) | 13 before, 13 after |
| racket depth | lte 0.04 frame | Shelton 3 serves: -2.26 to -0.85 torso | | lte 0.34 torso (converted) | 0 |

Open-side rules (no open-side pro footage; the captain's five open-side reference serves, release, trophy pose and contact frames only, flag nothing before or after):

| Rule | Old range | New range |
|---|---|---|
| release hand-eye height | -0.04 to 0.10 frame | -0.38 to 0.95 torso |
| racket drop ball height | 0.24 to 0.42 frame | 2.12 to 3.71 torso |
| racket drop ball front | -0.05 to 0.12 frame | -0.25 to 0.60 torso |
| contact shoulders stacked | -0.09 to 0.04 frame | -0.45 to 0.20 torso |
| the other 5 | unchanged | unchanged |

Conversion basis for every converted rule: old bound divided by the median torso length at that phase in the clips the rule was set on, times 0.5625 (the app's 720 by 1280 capture) for x readings. Behind-server: 0.133 at release and 0.117 at racket drop (the captain's 18 behind serves). Open side: 0.105 at release and 0.113 at trophy pose and contact together (five reference serves; their racket drop frames were not kept, so the ball rules use that second value). `test_open_side_distance_ranges_are_the_old_bounds_converted_to_torso_lengths` pins each open-side bound to this basis.

The captain's serves, scored at the hand-labeled frames (12 toss left/right and 1 trophy toss arm vertical at the frames the engine picks): recorded here, not pinned.

## Known problems left open

- **Elbow to torso lower bound is 0.** The lowest fitted serves read 2° and 13° with every joint at confidence 0.6 to 0.8: the elbow is foreshortened toward the camera, which no confidence test calls a pose failure, and no footage is on this machine to look at the frames. So no serve was dropped. The Set Goal goal "hitting elbow out from torso" can no longer ask the player to lift the elbow (a miss below the range cannot happen).
- **Release hand-eye height at engine-picked frames.** On pro clips `detect_phases` places release up to 0.66 s from the labeled release (5 of 20 serves are over 0.15 s off), and three Shelton serves then read 0.86 to 0.89, past the fitted 0.82. The picked-frame test leaves that rule out until release detection is retuned (not in this piece).
- **Chest up** was not built (the captain's answer: behind only, backlog). The candidate reading (trunk from vertical at trophy pose) was measured: fitted pros 0 to 25°, one-frame error median 1.3° and p90 2.2°, so from behind the error is small against the spread; the captain's condition for skipping it (that the reading cannot be told from measuring error) was not shown.
- Distance rules now need both shoulders and both hips readable; an unreadable rule is skipped, and Set Goal counts a skipped goal rule as passed.

## Where this differs from the approved plan

- The plan counted on six pros and 88 serves; piece 1 delivered 20 (9 Alcaraz, 11 Shelton), so ranges rest on two pros and 16 fitted serves.
- Nothing from the side exists, so no open-side rule was re-fitted. MYSE-57 tracks the wider footage search.
- The ball was found in 1 of 20 pro serves, so the toss rules were converted, not re-scored on pros.
- The open-side racket drop check that reads no ball is not built: no open-side racket drop data. MYSE-50 stays blocked on it.
- Published values (Kovacs and Ellenbecker 2011; Jacquier-Bret and Gorce 2024) were not consulted for direction or size.
