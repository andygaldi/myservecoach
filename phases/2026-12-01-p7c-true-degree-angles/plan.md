# Phase P7c — Plan

## Group 1 — Backend: true-degree angles (surface: `backend`)

- `Frame.aspect_ratio`; `angle_xy` and `frame_aspect` in `angles.py`; every angle helper and the
  `angle`/`angle_from_vertical` metrics use `angle_xy`.
- Pose, segment/video and goal-session routers stamp `image_aspect_ratio(img)`; `goal_session_buffer`
  keeps it; `build_frame_sequence` stamps it.
- Tests: `test_angles.py`, `test_rules.py`, endpoint and buffer tests (pixel-space fixtures with known
  angles at several aspect ratios).

## Group 2 — Backend: recalibration (surface: `backend`)

- Measure the five reference serves and the held-out clips with the real model; set the five thresholds
  in `rules.json`; add `tests/fixtures/reference_serve_phase_frames.json` and a test that every
  reference serve passes every angle rule.
- Re-run segmentation on the calibration clips; record the result in validation.md.

## Group 3 — iOS (surface: `ios`)

- `BackendFrame.aspectRatio` (wire name `aspect_ratio`), `PoseFrame.aspectRatio` stamped from the image,
  `VisionJointMapper` pass-through.
- `CueOverlayGeometry` builds vectors with x scaled by `effectiveAspectRatio` (ratio 1 when missing).
- Tests: portrait true-degree rays, legacy frame drawn squashed, decode/encode wire name.

## Group 4 — Docs and tooling

- `calibration_report.py` uses the video's ratio; roadmap P7c entry; P6c note resolved; this folder.
