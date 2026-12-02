# Phase P7b — Validation

## Definition of Done

| Check | How to verify |
|---|---|
| Left/right check passes on all 11 clips and fails on an injected swap | `backend/.venv/bin/python backend/tools/left_right_check.py --keypoints-dir backend/tests/fixtures/behind_server`; `pytest backend/tests/test_behind_server.py` |
| Serve count from behind matches ground truth on every blocking clip | `pytest backend/tests/test_behind_server.py -k serve_count` |
| `view` selects the rule set; unknown view is 422; cross-view goal rule is 400 | `pytest backend/tests/test_behind_server.py` |
| Angle reaches the backend and is persisted and shown | `scripts/verify.sh ios` — pipeline, view model, service, persistence and history-row tests |
| Open-side behavior unchanged | `scripts/verify.sh backend` and `scripts/verify.sh ios` |

## Run Notes

**Step zero (11 clips, real RTMPose, stride 2).** No frame had three or more left/right pairs swap at once. 19 of about 31,000 checked pairs were flagged (ballbounce 8, shadowswing 7, toss-and-catch 3, flat_4serve 1–2). The toss (left) wrist peaked before the hitting (right) wrist in every counted serve, by 0.07 s once and 0.60–0.93 s otherwise. The gate passes; the phase keeps its planned shape. A shoulder-x ordering signal (right shoulder right of left in the image) was rejected as an identity test: it holds on 50–88% of frames because the torso rotates, so it measures body turn, not swaps.

**Serve count from behind.** 10 of 11 clips exact, including both held-out clips, both 60 fps clips, idle (0), toss-and-catch (3) and ball-bounce (3). Shadow swing reads 3 against 2 real serves, non-blocking as on the open side.

**Phase detection from behind.** Contact sheets of the detected phases were inspected for 11 of the 18 flat serves (flat_1serve, flat_4serve, flat_3serve_60fps and the 3-serve 30 fps held-out clip): release, trophy, racket drop, contact and finish sit on the expected body positions. The `start` frame of the first serve in a clip can land on a bystander at the frame edge, as on open-side clips. These are visual checks, not hand-labeled timestamps; `segmentation_ground_truth.json` has no behind-server phase entries.

**Rule calibration.** Phase frames came from `detect_phases` (with detections), not hand labels. 13 serves from the five non-held-out flat clips set the thresholds; the 5 serves in the two held-out flat clips were evaluated afterwards.

| Rule (behind_server_) | Train min–max | Held-out | Threshold |
|---|---|---|---|
| release_toss_arm_straight | 148.6–179.9 | 153.7–171.8 | gte 140 |
| release_toss_hand_eye_height | -0.051–0.057 | -0.030–0.066 | -0.08–0.10 |
| trophy_hitting_elbow_shoulder_line | 150.5–178.8 | 160.9–173.2 | 140–180 |
| trophy_toss_arm_straight | 167.0–180.0 | 157.9–179.0 | gte 155 |
| trophy_toss_arm_vertical | 7.5–29.9 | 0.7–35.1 | lte 40 |
| contact_left_hip_angle | 136.9–176.3 | 143.3–169.8 | 120–180 |

No behind-server rule fires on any of the 18 serves. The footage is one player's good serves, so this proves thresholds are not too tight, not that they catch faults.

**Known limits.** One player, right-handed, flat serves only. No behind-server footage of a faulty serve, so firing from behind is covered only by the shared rule engine's tests. `segmentation_report.py --score` counts with the default context, which does not yet differ by view.
