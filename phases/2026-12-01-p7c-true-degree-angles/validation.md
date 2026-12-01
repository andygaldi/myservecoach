# Phase P7c — True-Degree Angle Numbers — Run notes

## What was measured

The five P5 reference serves (`serve_2`, `serve_3`, `serve_4`, `vesa_slow_mo`, `alcaraz_serve_1`) were
run through the real pose model once and their keypoints cached; each angle rule's metric was then
computed at the hand-labeled phase frame in the old squashed space (`aspect_ratio` forced to 1.0)
and in true degrees. The clips' real aspect ratios are 0.46 (1206×2622, four clips) and 0.80
(`serve_4`) — not the app's locked 0.5625 — so the squash the old thresholds were fitted in varied
per clip. Same method as P5: min–max envelope across the five serves, widened by a margin chosen by
inspection and rounded to 5°.

| Rule | Old (squashed) min–max | Old threshold | True-degree min–max | New threshold |
|---|---|---|---|---|
| `release_toss_arm_straight` | 162.7–178.8 | gte 155 | 146.6–178.1 | gte 140 |
| `trophy_hitting_elbow_shoulder_line` | 162.9–178.8 | 155–180 | 145.8–178.1 | 140–180 |
| `trophy_toss_arm_straight` | 150.4–179.6 | gte 145 | 161.4–179.8 | gte 155 |
| `trophy_toss_arm_vertical` | 1.7–35.0 | lte 45 | 0.8–17.9 | lte 30 |
| `contact_left_hip_angle` | 109.6–141.3 | 95–170 | 137.5–160.9 | 120–175 |

The hip rule's upper bound moved to 175 (not 170) because the held-out `serve_1` reads 173.4 in
true degrees where it read 168.4 squashed; with 175 every held-out rule keeps the pass/fail
outcome it had before.

## Held-out check (serve_1 informed the hip upper bound, so not purely non-tuning)

`serve_1.MOV` and `ag_three_serves.MOV` (4 serves, 20 angle-rule measurements): the pass/fail
outcome is identical before and after for all 20 (`trophy_toss_arm_vertical` fires on 3 of 4
serves both ways; the rest pass).

## Not changed

- Phase detection and segmentation still measure in the squashed space (`arm_straightness_angle`,
  `knee_flexion_angle`, `forearm_angle_from_vertical` keep their signatures); their tests pin it.
- Saved results keep the numbers and thresholds they were produced with. Their overlay is drawn at
  ratio 1 (the squashed space their numbers are in) when the frame carries no `aspect_ratio`.
- `y_diff`, `x_diff` and ball-offset metrics are normalized-unit distances, not angles, and keep
  their thresholds.
