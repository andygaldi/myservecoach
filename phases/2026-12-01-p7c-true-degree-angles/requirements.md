# Phase P7c — True-Degree Angle Numbers (2D) — Requirements

## Scope

Report angle metrics in true degrees. Keypoints are normalized x by width and y by height, so every
angle was measured in a squashed unit square: at 720x1280 a limb truly 30 degrees off vertical read
about 45.8 degrees, and P6c was the first phase to print that number with a degree sign. The captain
chose "true degrees: numbers match the body, recalibrates 5 rules" over dropping the degree sign or
leaving the numbers.

## In Scope

- `Frame.aspect_ratio` (width / height, optional, must be positive), stamped wherever the backend
  builds a frame from an image and carried through iOS decode, re-post and persistence.
- One angle space: `angle_xy` scales x by the frame's ratio and every angle helper and rule metric
  uses it (`compute_angle` callers, `segment_angle_from_vertical`, arm, knee and forearm helpers).
- Recalibrate the five angle rules on the five reference serves: `release_toss_arm_straight`,
  `trophy_hitting_elbow_shoulder_line`, `trophy_toss_arm_straight`, `trophy_toss_arm_vertical`,
  `contact_left_hip_angle`.
- iOS overlay: ideal rays and arcs derived in true-proportion space so the drawing matches the number.
- `calibration_report.py` elbow stat in true degrees.

## Out of Scope

- Retuning phase detection (see decisions).
- Behind-server thresholds (P7b).
- Non-angle metrics (`y_diff`, `x_diff`, ball offsets).

## Key Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Angle space | True degrees, via `aspect_ratio` on the frame | The captain's choice; frames know their own ratio, and the reference clips are 0.46 and 0.80, not the app's 0.5625. |
| Missing `aspect_ratio` | Backend: 9:16. iOS drawing: ratio 1 | A frame without it posted to the backend is a current-format capture. A frame without it on iOS was saved before this phase, so its stored numbers are squashed and must draw in that space. |
| Saved results | Unlabeled, unchanged | They keep the numbers and thresholds they were produced with. |
| Phase detection | Converted to true degrees | Plan named it; the captain accepted the one extra failure it causes on the calibration clips (vesa_slow_mo trophy pose) rather than keeping a second angle space. |
| Thresholds | Min-max envelope of the five reference serves plus a margin, rounded to 5 degrees | Same method as P5. The hip upper bound is 175 so held-out serve_1 (173.4 true) keeps its old outcome. |

## Context

Resolves the P6c note "angle captions are aspect-distorted". Pull requests target `develop`.
