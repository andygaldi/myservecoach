# Phase P7d — Ball Detection & Phase Retune (2D) — Requirements

## Scope

Find the tossed ball more often, pick the right one when several are found, and retune phase
placement against the hand-labeled serves. The roadmap review after P7b measured the ball found
near the player in 57% of behind-server toss frames at today's detector setting (yolo11n, input
640) against 87% at full size (1280), and found two or more ball boxes in about a fifth of toss
frames at full size while the engine took the first box.

## In Scope

- `ObjectDetectionModel` runs at input size 1280 (`DETECTION_IMAGE_SIZE`), small model kept.
- `pick_toss_ball`: the ball box nearest the toss hand replaces "first ball box" in release
  placement (`phases.py`) and the ball-offset rule metrics (`rules.py`); contact measures the
  ball nearest the racket.
- Re-score phases on the seven open-side clips and the 18 labeled behind-server serves, and
  retune contact's wrist/proximity weights where the new detections move a phase.
- `tools/phase_score.py`: scores `detect_phases` against any hand-label file, caching pose and
  detections so a heuristic change is re-scored without re-running either model.
- Behind-server ball-height rule re-tried; added only if it calibrates on the 18 serves.
- Set Goal latency re-measured with `tools/goal_latency_probe.py`.

## Out of Scope

- Training a tennis-ball model or ball tracker (only if full size fell short; it did not).
- The medium model (161 ms per frame against 50 ms; phase scores did not need it).
- Lite mode, which never calls the detector.
- A new detection baseline for `pose_benchmark.py`, and an Assessment on a real iPhone from
  each angle: both need the captain's device or are listed under validation.md's open rows.
