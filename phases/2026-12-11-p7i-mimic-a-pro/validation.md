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
