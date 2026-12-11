# Phase P7i — Validation

## Part 2 — Definition of Done

| Check | How to verify |
|---|---|
| Profiles build from the committed fixtures; bands never narrower than measuring error; two serves per pro held out; step-zero gate | `scripts/verify.sh backend` (`tests/test_pro_profile.py`) |
| Committed profiles match a fresh build | same test file |
| Step-zero report | `python backend/tools/pro_profile.py --view behind_server` |
| No rule, engine or app change | `git diff develop` touches only `backend/tools`, `backend/pros`, `backend/tests`, `phases`, `specs/roadmap.md` |

## Part 2 — Step-zero report (behind the server)

Source: the 9 Alcaraz and 11 Shelton court-level behind serves in `backend/tests/fixtures/pro_serves` (Alcaraz 2026-03-07; Shelton 2025-12, frames mirrored before pose estimation so they read right-handed). Seven Alcaraz and 9 Shelton serves are fitted; 2 each are held out. Bands: median plus or minus the larger of the spread (standard deviation) and the one-frame measuring error (90th percentile); the close band doubles it. A checkpoint is included when at least 5 fitted serves read it: the 7 rules below. The 3 ball rules read in too few serves and are not included.

| Checkpoint | Phase | Ben Shelton median [match band] | Carlos Alcaraz median [match band] | Separates | Bands disjoint |
|---|---|---|---|---|---|
| `behind_server_release_toss_arm_straight` | release | 151.959 [133.5879, 170.3312] | 155.605 [145.4426, 165.7679] | no | no |
| `behind_server_release_toss_hand_eye_height` | release | -0.664 [-1.2146, -0.1133] | -0.1282 [-0.6017, 0.3453] | no | no |
| `behind_server_trophy_toss_arm_straight` | trophy_pose | 171.808 [167.2067, 176.4102] | 170.081 [163.6136, 176.5491] | no | no |
| `behind_server_trophy_toss_arm_vertical` | trophy_pose | 16.1569 [12.5273, 19.7866] | 4.2364 [0.0, 12.0118] | yes | yes |
| `behind_server_trophy_hitting_elbow_torso` | trophy_pose | 65.1841 [37.5771, 92.791] | 32.6334 [1.9396, 63.3272] | yes | no |
| `behind_server_contact_shoulder_angle` | contact | 104.951 [66.4679, 143.4347] | 105.51 [82.0142, 129.0048] | no | no |
| `behind_server_contact_left_hip_angle` | contact | 135.51 [112.6109, 158.4086] | 135.098 [114.065, 156.1309] | no | no |

Checkpoints that separate the pros: 2 of 7 included (1 when the match bands may not overlap at all).
CONTINUE: at least 2 separate.

Held-out serves graded against their own pro (included rules only):
- carlos_alcaraz: 10 match, 4 close, 0 off over 2 serves
- ben_shelton: 9 match, 4 close, 1 off over 2 serves

**Reading.** Two checkpoints separate the pros on the gate's definition (each pro's median falls outside the other's match band): toss arm from vertical at trophy pose (Shelton 16.2 degrees, Alcaraz 4.2; the bands do not overlap) and hitting elbow to torso at trophy pose (65 against 33 degrees; the bands overlap). The gate meets its line at exactly 2. On the stricter reading, where match bands may not overlap at all, only 1 separates. The elbow reading is foreshortened from behind and has the widest spread (27.6 degrees for Shelton), so the second separating checkpoint is weak. The result repeats the roadmap's preview rather than improving it; the decision to proceed to part 3 (engine pro layer) is the captain's. This stop covers checkpoint positions only; part 6's movement check is separate.

Held-out serves grade against their own pro's profile at 10 of 14 match and 4 close (Alcaraz) and 9 of 14 match, 4 close and 1 off (Shelton), counted over the 7 included checkpoints on 2 serves each.

## Part 2 — Run notes

- Tests added in `tests/test_pro_profile.py` were run against 8 deliberate breaks (band ignoring measuring error, held-out serves fitted, included at any sample size, no angle clip, skeleton not in torso units, gate never stopping, gate always separating, mirrored flag dropped); each failed at least one test and the restored code passes. 14 tests, 10 consecutive passes, full backend suite 614 passed, 3 skipped, `ruff check` clean.
- `source_handedness` and `mirrored` are both recorded. The stored skeleton and readings are in the mirrored (right-handed) form for Shelton; part 3's engine must mirror his target when drawing for a right-handed player, and a left-handed player is a later question.
