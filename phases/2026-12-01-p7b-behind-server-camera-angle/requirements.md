# Phase P7b — Behind-Server Camera Angle (2D): Requirements

## Scope

**In scope**
- Step zero: check that the pose model keeps left and right straight from behind, on all 11 behind-server clips in `backend/tools/calibration_data/behind_server/` (`backend/tools/left_right_check.py`).
- Serve counting from behind: ground-truth counts for the 11 clips in `segmentation_count_ground_truth.json`, scored on committed real-keypoint fixtures.
- One per-session context (`ServeContext`: view and handedness) replaces the `HANDEDNESS` module global in `phases.py`; `view` is threaded through `/v1/analyze`, `/v1/segment` and `/v1/segment/video`.
- A behind-server rule set in `rules.json` next to the nine open-side rules, which are untouched.
- iOS: a `RecordingAngle` type, its own persisted `ServeSession.recordingAngle` field, an angle picker for Pro 2D Assessment, and the angle named on the results screen and history row.

**Out of scope**
- A left-handed picker or left-handed behavior (no footage to validate against; `Handedness` admits only `"right"`).
- Set Goal from behind. Goal rules belong to a view; Set Goal stays open side and the picker is hidden for it.
- New behind-only biomechanics rules (lateral toss placement, shoulder-hip separation) and `racket_drop_ball_*` rules. See Key Decisions.
- Per-view segmentation or phase-detector constants. See Key Decisions.

## Key Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Per-view detector constants | None added; the context carries `view` so they can be, but every constant is shared | Existing constants count 10 of 11 clips correctly from behind and place contact within 0.075 s of a hand label on all 18 flat serves; the pose-only path misses one serve and, with generic ball detections, two more misplace trophy pose and racket drop (run notes). The misses are in shared detection logic, so no per-view constant is added. The roadmap assumed per-view constants would be needed; the data says they are not. |
| Behind-server rule set | Six rules duplicated from the open-side set with thresholds fitted to behind-server flat clips | The angle and vertical-height rules still hold from behind. `contact_shoulders_stacked` (reads shoulder width from behind: 0.09–0.11 on every serve, so it fires on all of them) and `racket_drop_ball_front` (depth axis) are dropped. `racket_drop_ball_height` is dropped because ball detection from behind is too sparse (8 of 13 serves) and noisy to calibrate. |
| Rule ids | `behind_server_<open-side id>` | `RULE_IDS` and `RULES_BY_ID` are keyed by id; unique ids keep each view independently calibratable. |
| Goal rules across views | `score_segment` rejects a goal rule from another view (HTTP 400) | A rule from the other view never fires, which would read as a pass. |
| Handedness | `ServeContext.handedness` is `Literal["right"]` | P6d ruled an untested second value speculative scope. |
| `shadowswing` clip | Non-blocking, counter reads 3 vs 2 | Same documented limitation as the open-side clip. |

## Context

P6d moved the serve count onto the hitting wrist and flagged `HANDEDNESS` as a P7b prerequisite. P7c (true-degree angles) landed first so behind-server thresholds are fitted in true degrees.
