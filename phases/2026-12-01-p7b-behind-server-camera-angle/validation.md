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

**Phase detection from behind (hand-labeled).** All 18 serves in the seven flat-serve clips were labeled by hand from per-frame contact sheets (release, trophy pose, racket drop, contact; `backend/tools/behind_server_phase_labels.json`, label precision one sampled frame, 0.03 to 0.07 s). The first pass, using the open-side detector unchanged with the ball and racket detections `/v1/analyze` receives, put trophy pose and racket drop 0.23 to 0.46 s early on two serves (the second serve of the 3-serve 30 fps held-out clip and the first serve of the 4-serve clip), and a pose-only run missed one more serve by seconds. Cause: the trophy search scores crouch depth and toss-arm straightness together, and from behind the toss arm reads straightest as it rises, 0.2 to 0.5 s before the trophy pose. That signal now applies only on the open side; behind-server trophy pose uses crouch depth alone (`detect_phases`, `context.view`). After the change, against the hand labels with the detections committed beside the keypoints (`tests/fixtures/behind_server_detections/`, ball and racket boxes from the project's generic YOLO model): contact within 0.07 s on all 18 (tolerance 0.075), trophy pose within 0.11 s, racket drop within 0.10 s (tolerance 0.13 each) and release within 0.11 s (the test allows 0.15 s, because the detector reads the hand peak, which runs up to 0.1 s ahead of the frame where the ball visibly leaves the hand). The same numbers hold on unrounded keypoints from the original run. Open-side phase detection is unchanged. `start` and `finish` were not labeled. Without detections (not what production sends) the first serve of the 2-serve 30 fps held-out clip still places release 7 s early; that path is not tested.

**Rule calibration.** The six thresholds were first fitted on `detect_phases` frames from 13 serves in the five non-held-out flat clips, with 5 serves in the two held-out flat clips evaluated afterwards. After the trophy fix and the labels, the six metrics were re-measured at the hand-labeled frames of all 18 serves (`test_behind_server_rules_pass_on_the_hand_labeled_frames_of_good_serves`); the thresholds stay because every good serve passes with margin.

| Rule (behind_server_) | At labeled frames, 18 serves | Threshold |
|---|---|---|
| release_toss_arm_straight | 145.8–177.1 | gte 140 |
| release_toss_hand_eye_height | -0.042–0.046 | -0.08–0.10 |
| trophy_hitting_elbow_shoulder_line | 150.0–178.3 | 140–180 |
| trophy_toss_arm_straight | 162.9–179.9 (17; one frame has a joint under the confidence floor) | gte 155 |
| trophy_toss_arm_vertical | 0.0–35.5 (17, same frame) | lte 40 |
| contact_left_hip_angle | 136.7–175.0 | 120–180 |

The tightest margin is trophy_toss_arm_vertical (35.5 against 40).

No behind-server rule fires on any of the 18 serves. The footage is one player's good serves, so this proves thresholds are not too tight, not that they catch faults.

**Known limits.** One player, right-handed, flat serves only. No behind-server footage of a faulty serve, so firing from behind is covered by a perturbed real serve (`test_analyze_behind_server_flags_a_collapsed_hip_at_contact`, through `/v1/analyze`) and the shared rule engine's tests, not by a real fault. `segmentation_report.py --score` counts with the default context, which does not yet differ by view.
