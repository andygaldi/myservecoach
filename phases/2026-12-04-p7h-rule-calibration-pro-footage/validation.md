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

Margin: 90th-percentile one-frame error on each side of the fitted pros' spread (16 fitted serves: 7 Alcaraz, 9 Shelton; 4 held out, which must pass, otherwise the margin widens to the largest error). Angle bounds round outward to whole degrees and stay within 0 to 180. The pro-fit command prints these numbers; `test_rules_json_holds_the_range_the_analysis_tool_fits_from_the_pro_serves` ties them to rules.json. Torso readings are shoulder-midpoint to hip-midpoint lengths in image-height units (`angles.torso_length`), a new ruler and not the one `phases.py` uses. Published values are a direction-and-size check, never a 2D number (see "Published values" below).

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
- **Release hand-eye height at engine-picked frames.** On pro clips `detect_phases` places release up to 0.66 s from the labeled release (5 of 20 serves are over 0.15 s off), and three Shelton serves then read 0.86 to 0.89, past the fitted 0.82. The picked-frame test leaves that rule out until release detection is retuned. The captain chose to leave it out of P7h and file the release-timing fix for the roadmap review (MYSE-62).
- **Chest up** is not built, after measuring (see "Chest up from behind" below). The captain's answer was to measure the plan's reading and add the goal only if it works; it does not.
- Distance rules now need both shoulders and both hips readable; an unreadable rule is skipped, and Set Goal counts a skipped goal rule as passed.

## Chest up from behind

The captain chose to measure the plan's reading and add the chest-up goal now only if it works. The reading is the torso length (shoulder midpoint to hip midpoint) at racket drop over the server's standing torso length (median over the frames from 2.0 s to 0.3 s before release); a chest tilted up shortens the torso seen from behind. `analyze_angles.chest_up_ratio` measures it; the pro-fit command prints it (`evidence/chest-up-pro-report.txt` of this task).

| Serves | Ratio at racket drop | One-frame error |
|---|---|---|
| 16 fitted pro serves | 0.79 to 2.31 (the standing torso itself varies by up to 64% within a serve) | median 0.05, p90 0.11, max 0.30 |
| the pro serves whose standing torso is steady (spread under 10%, 12 of 16) | 0.79 to 1.73 | |
| the captain's 18 behind serves (30 and 60 fps phone clips) | 0.87 to 1.03 | up to 0.14 |

Result: **it does not work.** The pros' ratios mostly sit at 0.79 to 0.98 and the captain's at 0.87 to 1.03, a gap of about one one-frame error (0.11). The broad pro range (to 2.31) comes from the camera zooming or cutting and the server walking in, not from the chest: the standing reference is not one length. A range wide enough to hold every pro would pass every serve; a tight one flags pros and the captain's serves alike. So no rule, spoken cue, goal or overlay was added, and the goal stays in the backlog (MYS-68). A fixed-camera reading (a side view, or a standing torso taken from the same still camera) would be the next thing to try. The earlier candidate (trunk angle from vertical at trophy pose, pros 0 to 25°, error p90 2.2°) reads the trunk's sideways lean from behind, not the chest, so it is not the check the captain asked about.

## Published values

Direction and size only; none sets a 2D number. Sources: Kovacs and Ellenbecker 2011 (K&E) and Jacquier-Bret and Gorce 2024 (J-B&G), as the approved plan cites them. Most published readings are 3D and are not the 2D reading a rule takes, so a row says where the readings differ instead of claiming agreement.

| Published reading | Rule it speaks to | Our range | Direction and size |
|---|---|---|---|
| Toss slightly to the side of overhead (K&E; no size given) | behind toss left/right | within ±0.14 torso lengths of the nose-to-hitting-shoulder span | Direction only. The rule accepts the ball on either side of the span, so it does not encode "to the side"; the old band flagged 13 of the captain's 18 serves, 12 of them on the hitting side. Converted, not re-scored (ball found in 1 of 20 pro serves). |
| Shoulder elevation at impact 110.7 ± 16.9° (J-B&G) | behind contact shoulder angle | 70 to 180° | Different reading: the paper measures the hitting arm's elevation against the trunk, the rule the shoulder line against the left side of the trunk (left hip, left shoulder, right shoulder). No agreement is claimed; our range is far wider than ±17°, as the 2D error from far-end footage (p90 26.9°) requires, and passes almost every serve. |
| Trunk inclination at trophy pose 25.0 ± 7.1° (J-B&G) | none | | No rule reads it. The trophy trunk-from-vertical candidate (pros 0 to 25°) reads the trunk's sideways lean from behind, a different quantity. |
| Front knee at trophy pose 64.5 ± 9.7° (J-B&G) and front knee bend over 15° (K&E) | none | | No rule reads a knee bend; the hip rule reads shoulder-hip-knee. |
| Elbow bend at impact 30.1 ± 15.9° (J-B&G) | none | | No rule reads the hitting elbow's bend. |
| Trunk tilt at contact 48 ± 7° (K&E) | none | | No rule reads trunk tilt at contact. |

Rules with a published counterpart: two (toss left/right in direction only, contact shoulder angle in a different reading). The other 17 have none; no source gives the ball, racket or most arm readings in 2D.

## Where this differs from the approved plan

- The plan counted on six pros and 88 serves; piece 1 delivered 20 (9 Alcaraz, 11 Shelton), so ranges rest on two pros and 16 fitted serves.
- Nothing from the side exists, so no open-side rule was re-fitted. MYSE-57 tracks the wider footage search.
- The ball was found in 1 of 20 pro serves, so the toss rules were converted, not re-scored on pros.
- The open-side racket drop check that reads no ball is not built: no open-side racket drop data. MYSE-50 stays blocked on it.
- Chest up: measured, not built, because the reading does not clear the measuring error (below).

# Open-side pro serves (side-on footage follow-up)

The wider footage search found court-level footage filmed square to the serve on the open side (the camera sees the chest at the trophy pose) in two practice clips from the Slow-Mo Tennis channel: the 2026 open-side serve compilation (YouTube `YwBC3QeCnvc`, Alcaraz and Shelton chapters) and a Shelton practice clip (`IQaEKk8luLM`). These fixtures use the piece 1 layout: keypoints and detections in `tests/fixtures/pro_serves*/`, labels in `tools/pro_phase_labels.json` with `view: open_side`, video kept in the git-ignored `tools/calibration_data/pros/`.

## Definition of Done

| Check | How to verify |
|---|---|
| Labels and fixtures agree; counts and held-out serves per pro and view; each view measured only on its own serves; the pose model follows the server | `scripts/verify.sh backend` (`tests/test_pro_footage.py`) |
| Left/right check passes on every open-side fixture | `python tools/left_right_check.py --keypoints-dir tests/fixtures/pro_serves` |
| Measuring report, one section per view | `python tools/analyze_angles.py --labels tools/pro_phase_labels.json --fixtures tests/fixtures/pro_serves --detections tests/fixtures/pro_serves_detections` |

## Serves built (open side)

| Pro | Handedness | Serves | Held out | Source |
|---|---|---|---|---|
| Carlos Alcaraz | right | 5 (3 Indian Wells March 2026, 2 Australian Open January 2026 practice) | 2 | compilation, Alcaraz chapter |
| Ben Shelton | left, frames mirrored | 4 (Indian Wells March 2026 practice) | 2 | 3 from the compilation's Shelton chapter, 1 from the practice clip |

- **Short of 10 per angle.** P7i needs 10 serves per pro per angle; these clips give 5 and 4. The search had estimated about 8 and 5: every slow-motion passage in both clips turned out to replay a serve also shown in real time (matched by the people and balls in the background), one Alcaraz passage is a forehand, and the practice clip's real-time serve at 1:00 is the compilation's Shelton serve at 3:59. 
- **Real-time passages only.** The clips publish at 60 fps. Release to contact reads 0.80 to 0.97 s for Alcaraz and 0.56 to 0.67 s for Shelton, in line with the behind fixtures (0.83 to 0.97 and 0.63 to 0.84), so these passages play at real speed and sampled frames are 1/30 s apart as in the app. Slow-motion replays are not used: their speed-up is not known.
- **Camera.** The Indian Wells passages are square to the serve. The two Australian Open serves are filmed from slightly in front of square, close in, and the hitting hand leaves the top of the frame around contact. The camera pans and zooms within a serve in all clips; distances are read in torso lengths.
- **Spectators.** Two Indian Wells Alcaraz serves have a seated spectator nearer the camera than the server; taking the largest person, as the pose model does by default, read the spectator for most of the serve. `tools/pro_serve_fixtures.py` gained an optional starting point for the server (`server_xy`), after which it follows the person nearest the server frame to frame. Three Alcaraz serves were built this way. The window can also be cut short at an edit (`start`, `end`); two Shelton serves end early at a cut.
- **Pose failure.** At the labeled racket drop of `alcaraz_side_iw26_01099` (held out) the pose model collapses both shoulders and both wrists onto one point; the frame is kept as read.
- **Labels.** Hand-labeled from per-frame contact sheets on the sampled-frame grid, with the behind-server definitions. Trophy pose here is the frame where the racket points up behind the head with the toss arm still up; it sits 0.20 to 0.34 s before contact, against 0.31 to 0.45 s in the behind labels, which were read without a clear view of the racket. Serve type could not be told: `unknown`. Dates are the month each event ran.
- **Left/right check.** All 9 pass with no swapped pairs; Shelton's mirrored frames read right-handed (toss wrist leads the hitting wrist by 0.23 to 0.27 s on the compilation serves and 0.57 s on the practice clip serve; Alcaraz reads 0.60 to 0.80 s).

## Measurements (open side)

Every open-side rule reads fewer than 10 fitted serves (5 fitted: 3 Alcaraz, 2 Shelton), so the report prints no fitted range; nothing in `rules.json` changes. Readings at the labeled frames (fitted serves; one-frame error is the change from reading one sampled frame early or late):

| Reading | Alcaraz | Shelton | One-frame error (median / p90) |
|---|---|---|---|
| Toss arm straight at release (deg) | 161 to 171 | 151 to 171 | 10.3 / 19.7 |
| Toss hand above eye at release (torso) | 0.14 to 0.36 | 0.24 to 0.61 | 0.21 / 0.24 |
| Hitting elbow-shoulder line at trophy (deg) | 177 to 180 | 177 to 178 | 6.0 / 14.8 |
| Toss arm straight at trophy (deg) | 157 to 162 | 168 to 174 | 14.6 / 16.3 |
| Toss arm from vertical at trophy (deg) | 1 to 6 | 13 to 42 | 15.0 / 24.9 |
| Left hip angle at contact (deg) | 106 to 139 | 134 to 146 | 10.9 / 17.9 |
| Shoulders stacked at contact (torso) | -0.17 to -0.10 | -0.23 to -0.17 | 0.13 / 0.17 |
| Candidate hitting wrist below shoulder at racket drop (frame height) | 0.00 to 0.02 | 0.02 to 0.05 | 0.05 / 0.07 |

- The ball was found at racket drop in 7 of 9 serves, against 1 of 20 from behind; one Shelton reading (ball 2.6 torso lengths behind him) is likely a wrong detection.
- Toss arm from vertical at trophy again separates the pros most (Alcaraz near vertical, Shelton 13 to 45 degrees), as it did from behind, but its one-frame error from the side is large.
