# Phase P7d — Plan

1. `object_detection.py`: `image_size` parameter, default `DETECTION_IMAGE_SIZE = 1280`, passed to
   both `predict` calls; `goal_latency_probe.py`'s duplicate predict call passes it too.
2. `phases.py`: `pick_toss_ball` takes the ball nearest the toss hand among boxes above the toss
   shoulder; release and `rules.py`'s `ball_offset_*` metrics use it. `nearest_ball` (no shoulder
   limit) serves contact: `_racket_ball_distance` measures the ball nearest the racket.
3. `tools/phase_score.py`; score open-side (`segmentation_ground_truth.json`) and behind-server
   (`behind_server_phase_labels.json`) at 640 and 1280, behind-server release at
   `BEHIND_RELEASE_TOLERANCE`.
4. Sweep `CONTACT_PROXIMITY_WEIGHT` on cached detections; set the weights in the plateau.
5. Regenerate the seven behind-server detection fixtures at 1280; commit a new
   `pose_benchmark.py` baseline.
6. Tests for each intent (see validation.md); mutation-check them.
7. `CueOverlayGeometry.swift` marks the ball whose offset matches the cue's measured value; Swift
   test with two balls.
8. `default_detection_device` (cuda, mps, else cpu); refit the two open-side toss ranges on nine
   serves with P5's margins.
9. Re-try the behind-server ball-height rule; probe Set Goal latency.
10. Gate: `scripts/verify.sh backend`, `scripts/verify.sh ios`, the scoring runs, and one
   Assessment on a real iPhone from each angle.
