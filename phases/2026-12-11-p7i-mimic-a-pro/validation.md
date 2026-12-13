# Phase P7i — Validation

## Part 2 — Definition of Done

| Check | How to verify |
|---|---|
| Profiles build from the committed fixtures; bands never narrower than measuring error; two serves per pro held out; step-zero gate | `scripts/verify.sh backend` (`tests/test_pro_profile.py`) |
| Committed profiles match a fresh build | same test file |
| Step-zero report | `python backend/tools/pro_profile.py --view behind_server` |
| No rule, engine or app change | `git diff develop` touches only `backend/tools`, `backend/pros`, `backend/tests`, `phases`, `specs/roadmap.md` and the `backend/pros/` line of `CLAUDE.md`'s layout |

## Part 2 — Step-zero report (behind the server)

Source: the 9 Alcaraz and 11 Shelton court-level behind serves in `backend/tests/fixtures/pro_serves` (Alcaraz 2026-03-07; Shelton 2025-12, frames mirrored before pose estimation so they read right-handed). Seven Alcaraz and 9 Shelton serves are fitted; 2 each are held out, and they shape no number in a profile, the measuring error included. Bands: median plus or minus the larger of the spread (standard deviation) and the one-frame measuring error (90th percentile); the close band doubles it. A checkpoint is included when at least 5 fitted serves read it: the 7 rules below. The other 3 behind-server rules (2 ball rules and racket depth) are not included: too few fitted serves read them.

| Checkpoint | Phase | Ben Shelton median [match band] | Carlos Alcaraz median [match band] | Separates | Bands disjoint |
|---|---|---|---|---|---|
| `behind_server_release_toss_arm_straight` | release | 151.959 [140.0665, 163.8526] | 155.605 [144.3097, 166.9008] | no | no |
| `behind_server_release_toss_hand_eye_height` | release | -0.664 [-1.2146, -0.1133] | -0.1282 [-0.6017, 0.3453] | no | no |
| `behind_server_trophy_toss_arm_straight` | trophy_pose | 171.808 [169.0725, 174.5444] | 170.081 [163.9687, 176.194] | no | no |
| `behind_server_trophy_toss_arm_vertical` | trophy_pose | 16.1569 [12.2906, 20.0233] | 4.2364 [0.0, 12.5464] | yes | no |
| `behind_server_trophy_hitting_elbow_torso` | trophy_pose | 65.1841 [37.5771, 92.791] | 32.6334 [1.9396, 63.3272] | yes | no |
| `behind_server_contact_shoulder_angle` | contact | 104.951 [85.4989, 124.4037] | 105.51 [82.0142, 129.0048] | no | no |
| `behind_server_contact_left_hip_angle` | contact | 135.51 [112.6109, 158.4086] | 135.098 [114.065, 156.1309] | no | no |

Checkpoints that separate the pros: 2 of 7 included (0 when the match bands may not overlap at all).
CONTINUE: at least 2 separate.

**Reading.** Two checkpoints separate the pros on the gate's definition (each pro's median falls outside the other's match band): toss arm from vertical at trophy pose (Shelton 16.2 degrees, Alcaraz 4.2) and hitting elbow to torso at trophy pose (65 against 33 degrees). The gate meets its line at exactly 2. On the stricter reading, where match bands may not overlap at all, none separate: toss arm from vertical misses by 0.3 degrees. The elbow reading is foreshortened from behind and has the widest spread (27.6 degrees for Shelton), so the second separating checkpoint is weak. The result repeats the roadmap's preview rather than improving it; the decision to proceed to part 3 (engine pro layer) is the captain's. This stop covers checkpoint positions only; part 6's movement check is separate.

Held-out serves graded against their own pro: Alcaraz 10 of 14 readings match, 4 close; Shelton 9 match, 4 close, 1 off (7 included checkpoints, 2 serves each).

## Part 2 — Run notes

- `tests/test_pro_profile.py` (17 tests, 10 consecutive passes) was run against 18 deliberate breaks of `tools/pro_profile.py`: band ignoring the measuring error, close band not doubled, no angle clip, held-out serves fitted, measuring error taken from held-out serves, included at any sample size or from 1 serve, skeleton without torso units or without aspect scaling, a phase dropped from the skeleton, gate never stopping, needing 3, or counting every checkpoint, separation never reported, mirrored flag, handedness or footage dates dropped, grade mixing close and match, other views overwritten. Each failed at least one test; restored code passes. Full backend suite 617 passed, 3 skipped; `ruff check` clean.
- `source_handedness` and `mirrored` are both recorded. Shelton's frames were flipped before pose estimation, so his stored readings and skeleton already read right-handed: part 3 draws them as stored for a right-handed player, and only showing his own left-handed motion flips them back.

## Part 3 — Held-out serves through the engine (behind the server)

`python backend/tools/pro_engine_grades.py`: the same 4 held-out serves as part 2's report, but phases come from the engine's own detection (`score_segment` with `pro` set), not the hand labels. Included checkpoints only, 7 per serve.

| Serves graded against | Alcaraz serves (2) | Shelton serves (2) |
|---|---|---|
| their own pro | 10 match, 4 close, 0 off | 8 match, 2 close, 4 off |
| the other pro | 8 match, 4 close, 2 off | 5 match, 7 close, 2 off |

Part 2's hand-labeled grading was Alcaraz 10 match, 4 close; Shelton 9 match, 4 close, 1 off. The difference is one serve, `shelton_behind_dec25_04642`: the engine places release at 463.90 s, on the trophy-pose frame, where the hand label is 463.52 s (0.38 s earlier). Its release and trophy readings then grade off (release toss arm straight, release hand-eye height, trophy toss arm straight, trophy toss arm vertical). The other three serves land every phase within 0.06 s of the labels. This is the release placement problem MYSE-62 covers; part 3 does not change release detection. Held-out serves, two per pro, remain too few to say more than that Alcaraz's grade match or close everywhere through the engine and that Shelton's serve with a mis-placed release is the exception.

Rule-variant layout: no rule copies; see the roadmap note. Both profiles load without a `standards/` collision (`pros/standards/` is a folder, not matched by `pros/*.json`).

## Part 3 — Run notes

- `tests/test_pro_layer.py` (17 tests) and `tests/test_pro_engine_grades.py` (2) were run against 13 deliberate breaks: shadow swing ignored by the comparison, the included flag ignored, passing checkpoints dropped, direction swapped, view check dropped, unknown pro accepted, `pro_comparison` always emitted, chunk endpoint ignoring or not validating the pro, analyze endpoint ignoring the pro, a band edge made exclusive, and detections dropped. Each failed at least one test (the first break only after adding the test that calls the comparison directly with unblanked shadow phases, because `score_segment` already blanks them); restored code passes. Ten consecutive passes. Full backend suite 494 passed, 3 skipped, with 3 test modules (`test_lift_motionbert`, `test_pro_footage`, `test_serve_movement`) not collected locally because a stray `tests` package in the local venv shadows the repo's; CI is unaffected. `ruff check` clean.
- Without a pro the JSON keeps exactly `cues`, `summary`, `phases`, `goal_result` (`pro_comparison` is declared with `exclude_if` null).
- Per-test failure, one targeted break each: a pro that alters a cue fails `test_a_pro_changes_no_cue_no_phase_and_no_goal_result`; a profile entry with the wrong metric fails `test_the_committed_profiles_ride_rules_json_without_copying_it`; the comparison walking court rules in a shadow swing fails `test_the_comparison_itself_skips_what_a_shadow_swing_cannot_read` (the end-to-end shadow test cannot fail from the comparison's own filter, because `score_segment` strips release and ball boxes first, and says so); `pro_comparison` always emitted fails `test_without_a_pro_the_response_has_exactly_the_fields_it_had_before`. The other tests were each broken by the 13 breaks above.

## Part 6a — Step zero: movement (behind the server)

Source: the same 9 Alcaraz and 11 Shelton court-level behind serves as part 2 (7 and 9 fitted, 2 each held out; Shelton mirrored). Events come from the engine's body rules (`app/engine/movement.py`), not the hand labels. Run: `python backend/tools/pro_movement.py --view behind_server`.

**Held-out serves against their own profile** (8 graded features in each of 2 stretches, plus the release to trophy pose time: 34 readings per pro). Alcaraz 30 match, 4 close, 0 off; Shelton 34 match, 0 close, 0 off. Against the other pro's profile the same serves grade 18 match, 11 close, 5 off (Alcaraz's serves against Shelton) and 19 match, 13 close, 2 off (Shelton's against Alcaraz). The first condition holds.

**Features that separate the pros.** Each pro's median curve graded against the other's profile (shown as Shelton against Alcaraz, then the reverse):

| Stretch | Feature | Grades |
|---|---|---|
| start to trophy pose | release to trophy pose time (Alcaraz 0.533 s, Shelton 0.267 s, spread 0.067 s) | off, off |
| start to trophy pose | front knee angle | close, off |
| start to trophy pose | feet apart, shoulder coil | close, match |
| start to trophy pose | toss arm from vertical, trunk side lean | close, close |
| start to trophy pose | back knee angle, hips over the front foot, hip-shoulder separation | match, match |
| trophy pose to contact | all 8 graded features | match, match |

One feature grades off in both directions (the release to trophy pose time) and two grade off in at least one (that and the start-to-trophy front knee angle). Part 2 read separation as "off in both directions" (picking the other pro changes the grade of a typical serve of either), and this gate follows it: **1 of the 2 needed. STOP before 6b.** On the looser either-direction reading the count is exactly 2, and that one rests on the pros' spreads differing (Shelton's front knee spread is 15 degrees, Alcaraz's 11), not on a larger gap. The decision to continue is the captain's.

**Reading.** Trophy pose to contact separates nothing: that stretch lasts 0.3 to 0.4 s, so one pose in time (the measuring error floor on every spread) moves the toss arm by 45 to 60 degrees and the knees by 22 to 29, wider than the pros differ. The start stretch is where they differ: Alcaraz takes about twice as long from release to trophy pose (0.53 s against 0.27 s on body-placed events; on the hand labels 0.54 s against 0.36 s, still off both ways but Shelton's direction only just past the off line at about 2.1 spreads, because the body rule places his release late), and the front knee is the one curve that differs beyond Shelton's wider spread. The error floor, not the pros' own consistency, sets most trophy-to-contact spreads (for Alcaraz the standard deviation of the front knee is 5.0 degrees against an error of 22.2). The floor is the rule set for the layer; a finer floor would need more than 15 poses a second.

## Part 6a — Events and the release gate (MYSE-62)

The same 20 labeled serves, body-placed time minus hand label, in seconds:

| Event | placed | median | p90 | max | within one frame (1/30 s) |
|---|---|---|---|---|---|
| release | 20 of 20 | 0.036 | 0.119 | 0.165 | 10 of 20 |
| trophy_pose | 20 of 20 | 0.037 | 0.064 | 0.067 | 9 of 20 |
| racket_drop | 20 of 20 | 0.035 | 0.284 | 0.304 | 10 of 20 |
| contact | 20 of 20 | 0.011 | 0.038 | 0.041 | 17 of 20 |
| current detector's release (with ball boxes) | 20 of 20 | 0.063 | 0.251 | 0.660 | 4 of 20 |

**Does the body-placed release also serve MYSE-62?** Partly. That task's goal is a release within one sampled frame of the label on all 20 serves. The body rule gets 10 of 20 within one frame and none worse than 0.165 s, against 4 of 20 and a worst of 0.660 s for the detector (it places `shelton_behind_dec25_04642` on the trophy-pose frame; the body rule is 0.01 s from the label there). It is a large improvement and fixes the serve that cost part 3 a grade, but it does not meet one frame on 10 serves; the misses are mostly late (Shelton's release reads about 0.1 s after the label on 6 of 11 serves). MYSE-62 stays open for that residual, with the body rule as the better starting point; 6a did not change `detect_phases`.

Racket drop is the weak event: Shelton's drop reads 0.25 to 0.30 s before the label on 9 of 11 serves (the forearm's furthest swing from vertical comes early for him), Alcaraz's within 0.04 s. Nothing grades or times racket drop in 6a, so this changes no result; 6b's replay tick would show it wrong for Shelton, and the timeline should not tick it until it is fixed.

## Part 6a — Run notes

- `tests/test_pro_movement.py` (55 tests) and the added case in `tests/test_pro_profile.py` were run against 24 deliberate breaks: contact at the lowest wrist, a start lead of 0.3 s, trophy pose at the straightest knee, release not a crossing, a stretch without its end point, match ratio 1.5, close ratio 3, the smallest gap reported as the largest, feet apart signed, shoulder coil sign flipped, ankle rise graded, skeleton y not in torso lengths, a stretch outside the clip kept, the timing ratio signed, the half-coverage rule dropped, an ungraded feature keeping a grade, movement never built, frames not passed to the comparison, the error floor dropped from the spread, the timing floor dropped, held-out serves fitted, the gate counting either direction, a pro's own held-out serves ignored by the gate, and the positions tool erasing movement. The last survived until a test with a pro whose own held-out serves grade off was added; each then failed at least one test. Ten consecutive passes of both files (73 tests).
- `tools/serve_movement.normalize` now calls the engine's `resample`; its 172 tests (`test_serve_movement`, `test_us_open_serves`, `test_pro_footage`, `test_lift_motionbert`) pass.
- Without a pro the JSON is unchanged. With a pro, `pro_comparison.movement` is added (about 8 KB of skeleton points per response).
- The positions tool (`pro_profile.py`) keeps a view's `movement` when it rewrites the file.

## Part 6a2 — Step zero: hitting arm and body lean (behind the server)

Same 9 Alcaraz and 11 Shelton court-level behind serves (7 and 9 fitted, 2 each held out; Shelton mirrored). Run: `python backend/tools/pro_movement.py --view behind_server`. Report as printed:

```
Step zero, movement, behind_server

Ben Shelton: 9 fitted, 2 held out. Held-out serves, graded features:
- against own profile: 41 match, 1 close, 0 off of 42 readings
  - shelton_behind_dec25_03897: 21 match, 0 close, 0 off
  - shelton_behind_dec25_04642: 20 match, 1 close, 0 off
- against other pro's profile: 20 match, 14 close, 8 off of 42 readings
Carlos Alcaraz: 7 fitted, 2 held out. Held-out serves, graded features:
- against own profile: 36 match, 6 close, 0 off of 42 readings
  - alcaraz_behind_iw26_02595: 19 match, 2 close, 0 off
  - alcaraz_behind_iw26_02768: 17 match, 4 close, 0 off
- against other pro's profile: 18 match, 13 close, 11 off of 42 readings

Graded features, each pro's median curve graded against the other's profile (ben_shelton against carlos_alcaraz, then the reverse):
- start_to_trophy_pose: back knee angle: match, match
- start_to_trophy_pose: body lean over the front foot: off, close
- start_to_trophy_pose: body lean over the front foot at trophy pose: off, off
- start_to_trophy_pose: feet apart: close, match
- start_to_trophy_pose: front knee angle: close, off
- start_to_trophy_pose: hip-shoulder separation: match, match
- start_to_trophy_pose: hips over the front foot: match, match
- start_to_trophy_pose: hitting elbow height at trophy pose: off, off
- start_to_trophy_pose: hitting forearm from vertical: off, off
- start_to_trophy_pose: release to trophy pose time: off, off
- start_to_trophy_pose: shoulder coil: close, match
- start_to_trophy_pose: toss arm from vertical: close, close
- start_to_trophy_pose: trunk side lean: close, close
- trophy_pose_to_contact: back knee angle: match, match
- trophy_pose_to_contact: feet apart: match, match
- trophy_pose_to_contact: front knee angle: match, match
- trophy_pose_to_contact: hip-shoulder separation: match, match
- trophy_pose_to_contact: hips over the front foot: match, match
- trophy_pose_to_contact: shoulder coil: match, match
- trophy_pose_to_contact: toss arm from vertical: match, match
- trophy_pose_to_contact: trunk side lean: match, match

Held-out serves of each pro grade match or close on every graded feature against their own profile: yes.
Features off in both directions (the gate): 4 (need 2): body lean over the front foot at trophy pose (start_to_trophy_pose), hitting elbow height at trophy pose (start_to_trophy_pose), hitting forearm from vertical (start_to_trophy_pose), release to trophy pose time (start_to_trophy_pose).
Features off in either direction (the looser reading): 6: body lean over the front foot (start_to_trophy_pose), body lean over the front foot at trophy pose (start_to_trophy_pose), front knee angle (start_to_trophy_pose), hitting elbow height at trophy pose (start_to_trophy_pose), hitting forearm from vertical (start_to_trophy_pose), release to trophy pose time (start_to_trophy_pose).
CONTINUE to 6b.

Events against hand labels, all labeled serves (absolute seconds):

| Event | placed | median | p90 | max | within one frame (1/30 s) |
|---|---|---|---|---|---|
| release | 20 of 20 | 0.036 | 0.119 | 0.165 | 10 of 20 |
| trophy_pose | 20 of 20 | 0.037 | 0.064 | 0.067 | 9 of 20 |
| racket_drop | 20 of 20 | 0.035 | 0.284 | 0.304 | 10 of 20 |
| contact | 20 of 20 | 0.011 | 0.038 | 0.041 | 17 of 20 |
| detector release | 20 of 20 | 0.063 | 0.251 | 0.660 | 4 of 20 |
```

**Held-out serves against their own profile:** 21 graded readings per serve (start stretch: 10 curves, the release to trophy pose time and 2 trophy-pose readings; trophy pose to contact: 8 curves). Alcaraz 36 match, 6 close, 0 off; Shelton 41 match, 1 close, 0 off. Against the other pro's profile the same serves grade 18 match, 13 close, 11 off and 20 match, 14 close, 8 off. Condition one holds.

**Separation: 4 graded measures grade off both ways** (6a: 1; the lab found 4): the release to trophy pose time, the hitting forearm curve, hitting elbow height at trophy pose, and body lean over the front foot at trophy pose. Body lean over the whole stretch grades off one way and close the other, with the front knee angle. **CONTINUE to 6b.**

**Shoulder tilt, perspective check** (`tools/shoulder_tilt_perspective.py`, 834 US Open serves, a pinhole camera aimed at the chest, tilt at trophy pose read through it minus the level view, torso lengths; the pros' spread at trophy pose is 0.083):

| Phone | Median shift | 90th percentile of the absolute shift |
|---|---|---|
| 3 m behind, 0.8 m high | -0.137 | 0.243 |
| 3 m behind, 1.5 m high | +0.044 | 0.127 |
| 5 m behind, 0.8 m high | -0.083 | 0.150 |
| 5 m behind, 1.5 m high | +0.028 | 0.077 |
| 8 m behind, 0.8 m high | -0.052 | 0.095 |
| 8 m behind, 1.5 m high | +0.018 | 0.048 |

A low phone makes the near shoulder look higher and a high one lower. At 3 m and 0.8 m the median shift is 1.6 times the pros' spread, so shoulder tilt is **drawn, not graded** (`SHOULDER_TILT_GRADED = False`). Tried graded, shoulder tilt did not separate the pros either (curve match and close, trophy pose match and match). The camera height is above the ground, the depth is stretched 3 times as the phone-turn lab did (the lifter recovers about a third), and the pinhole model assumes 1.85 m for the dataset's 1.3-unit standing height and a chest-height aim. An earlier version of the tool put the phone above the pelvis instead of the ground and read depth unstretched; its numbers were wrong and are replaced here.

## Part 6a2 — Run notes

- `tests/test_pro_movement.py` was run against 10 deliberate breaks: body lean sign flipped, elbow height from the wrong shoulder, elbow height sign, shoulder tilt sign, the trophy reading taken from the first point, the trophy ratio left signed, the forearm graded after trophy pose, shoulder tilt graded, trophy readings never emitted, and step zero ignoring the trophy readings. Each failed at least one test.
- After review, `tests/test_shoulder_tilt_perspective.py` (6 tests) was added and five more breaks were run against both files: a trophy reading kept when the pose was unseen, step zero ignoring the separation count, body lean not graded at trophy pose (which also fails the held-out reading count), the tool always exiting 1, and the phone's height measured from the pelvis. Each failed at least one test. The step-zero separation test was rewritten after that break first survived: it now raises `MIN_SEPARATING` above the real count while each pro still matches their own serves. Restored code passes; ten consecutive passes of both files (69 tests).
- Backend suite: 566 passed, 3 skipped, with the three modules the local venv cannot collect (a stray `tests` package shadows the repo's) run in CI. `ruff check` clean.
- Without a pro the JSON is unchanged. With a pro, each movement feature gains a `point` field (null for a curve, `"trophy_pose"` for the trophy-pose reading), and the response gains two readings per start stretch (elbow height and body lean at trophy pose) and the curves of the four new features.

## Part 7 — US Open pros (behind the server, from the toss release on)

Run: `python backend/tools/us_open_pros.py --data backend/tools/calibration_data/us_open_2024`. Full table per pro: the tool's report (kept with the task's evidence).

- **Pros:** 42 pros besides Alcaraz have 30 or more grade-3 serves that read cleanly (2,333 serves: 1,881 fitted, 452 held out). The metadata alone counts 46 pros at 30 grade-3 serves; 387 serves have no keypoint file and 149 more are dropped (113 arm labels swapped, 36 folded knee), which takes three of them under 30. Alcaraz has 38 dataset serves and keeps his court-level profile. The camera pitch is 18.7 degrees overall, 83 matches with their own.
- **Left-handers:** the tool mirrors a serve for the players on its hand-entered list (Haddad Maia with 5 clean serves, Shapovalov with none). Neither reaches 30, so no shipped profile is mirrored; the mirroring is tested on skeletons. Donna Vekic (29 serves that read) loses 15 of 38 serves to swapped arm labels, the one near-threshold pro where that is common.
- **Positions, held-out serves against their own pro:** 2,063 match, 143 close, 42 off of 2,248 readings (92%, 6%, 2%).
- **Movement, held-out serves against their own pro:** 7,965 match, 1,134 close, 228 off of 9,327 graded readings (85%, 12%, 2%). The worst pros are Elise Mertens (29 off of 252), Wozniacki (14 of 205), Madison Keys (17 of 155) and Taylor Fritz (20 of 580).
- **Dataset against court level, Alcaraz:** his 38 US Open serves, built into the same kind of profile, grade every one of the 8 graded trophy pose to contact curves a match against his court-level profile (median curve against the court median and spread). The checkpoints were checked in MYSE-74; this is the same check for the movement features. No court-level profile holds a release to trophy pose stretch, so that stretch is not checked this way.
- **Coverage:** the release to trophy pose stretch is read from 22 to 111 fitted serves per pro; a stretch is left out of a profile under 20.

Reading: the dataset's pros are one set of numbers measured on a lifted skeleton, so they are less sharp than the court-level pros; bands are widened by the measuring error and by the pro's own spread, as in part 2. The comparison is a read of how close the player's serve is to that pro, not a pro-versus-pro separation test: part 7 has no step zero.

## Part 7 — Run notes

- `tests/test_us_open_pros.py` (15 tests), the added case in `tests/test_export_app_pros.py` and the four changed or added tests in `ProMimicTests` were written for this part. The Python tests were run against 12 deliberate breaks: the trophy elbow checkpoint added back, a threshold of 29, held-out serves fitted, no mirroring, credit dropped from the profile, the timing always put on the start stretch, a start stretch in the release stretch set, a court-level profile overwritten, credit left out of the app file, court pros not listed first, the model rejecting the release stretch, and no trophy-pose readings on the release stretch. Each failed at least one test; the threshold-29 break first survived a test that used the constant itself and was caught once the test used 29 and 30 as literals. Ten consecutive passes of the three test files (35 tests). The Swift tests were run once on the Simulator; no deliberate break was run on them.
- Backend suite: 824 passed, 3 skipped with a `tests` package shim for the stray package in the local venv; `ruff check` clean. `scripts/verify.sh ios` passes.
- `tools/pro_movement.build_movement` now computes each serve's curves once instead of once per feature; the committed court-level profiles are unchanged (`test_the_committed_movement_is_what_the_tool_builds_from_the_committed_fixtures`).
- Without a pro, and for Alcaraz and Shelton, a response is unchanged: the new stretch name only appears for a profile that holds it.
- Not done: no picture of the picker's credit line (needs the Simulator driven by hand); the on-court Assessment with a US Open pro picked (part of P7i's gate, the captain's step).

## Part 6b — Run notes (MYSE-97)

- **Where the plan fell short.** The profiles held the pro's moving skeleton but not when each event falls, so the pro could not play in real time. `tools/pro_movement.py` now writes `movement.events` (offsets in seconds from the pro's release, medians over the fit serves; additive, the rest of each profile is unchanged) and the response's `pro_comparison.movement` returns them as `pro_events`. Set Goal has no analyze response, so each goal chunk result now carries `replay` (the segment's frames and body-placed events) for the app to trim and keep.
- **Racket drop.** Shelton's profile omits `racket_drop` (`UNTRUSTED_EVENTS`), so the timeline never ticks it for him and line-up never anchors on it; Alcaraz keeps it, anchored only between trophy pose and contact.
- **Grading.** Per the answer on part 6b, only start to trophy pose is graded; trophy pose to contact is drawn ungraded. The replay screen itself shows no grades.
- **Clips.** Cut from 1.0 s before the release (or the segment start) to 0.3 s after contact, re-encoded at 1280x720 so the cut is exact, stored under app storage; sessions keep only the file name. Deleting a session removes its clips (`SessionPersistenceService.delete`).
- **Tests.** `tests/test_replay_events.py` (7) and `ReplayTests` plus two in `ProServeAnalysisPipelineTests`. Deliberate breaks, each failing tests: the Shelton omission dropped, the window lead halved, clip removal skipped on delete. Ten consecutive passes of the backend file and of `ReplayTests` with the pipeline tests (`-test-iterations 10`). Full `scripts/verify.sh ios` passes; backend 662 passed, 3 skipped with the three modules the local venv cannot collect run in CI; `ruff check` clean.
- **Not checked.** A real clip played on a phone: the screenshots came from the Simulator with real pro and Shelton keypoints over a placeholder video. Slow-motion and scrubbing feel on a device is unchecked. Set Goal does not yet pass a pro to the replay, so it shows the user alone there.

## Part 6c — Run notes (MYS-96)

- **How often a pro's own serves pass.** The 20 labeled behind-server serves (16 fitted, 4 held out), scored through `score_segment` as a goal with each pro picked:

  | Stretch | Own pro's serves that pass | Other pro's serves that pass |
  |---|---|---|
  | start to trophy pose | 6 of 20 (held out: 1 of 4) | 0 of 20 |
  | trophy pose to contact | 14 of 20 (held out: 4 of 4) | 11 of 20 |

  A pass needs every graded feature of the stretch (13 over the start stretch) at a ratio of 1 or less, so on the start stretch one feature a little past its spread fails the swing, and a pro's own serve usually does. On trophy pose to contact the pros' curves overlap, so the stretch passes the other pro's serves too. Both follow from the plan's rule and the step-zero results of part 6a2; the rule is one function (`movement_goals.passed`) if the home session shows it too strict.
- **Racket.** A shadow swing reads trophy pose to contact only with the new Racket in hand switch on. The backend cannot tell a racket from the swing's keypoints, so the switch is the player's word.
- **Tests.** `tests/test_move_like_goal.py` (21), the endpoint cases, and `MoveLikeGoalTests` (12). Deliberate breaks, each failing at least one test: a pass on any feature, the smallest gap named, the racket check dropped, the pro requirement dropped, a flipped back-foot phrase, a stretch with nothing graded passing, the racket filter dropped from the goal list, the closing replay offered for every goal, and the pro left out of the replay. Ten consecutive passes of both new test files (Python and `-test-iterations 10` on the Simulator). Backend 884 passed, 3 skipped; `scripts/verify.sh ios` passes; `ruff check` clean.
- **Not checked.** The one Set Goal shadow-swing session at home with a movement target (the gate), the Racket in hand switch and the goal list on a screen, and the replay opening at session end on a device. No picture of the new goal list.

