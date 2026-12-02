# Phase P7d — Plan

1. `object_detection.py`: `image_size` parameter, default `DETECTION_IMAGE_SIZE = 1280`, passed to
   both `predict` calls; `goal_latency_probe.py`'s duplicate predict call passes it too.
2. `phases.py`: `pick_toss_ball`; release uses it; `_racket_ball_distance` uses the ball nearest
   the racket. `rules.py`: `ball_offset_*` uses the ball nearest the toss wrist.
3. `tools/phase_score.py`; score open-side (`segmentation_ground_truth.json`) and behind-server
   (`behind_server_phase_labels.json`) at 640 and 1280.
4. Sweep `CONTACT_PROXIMITY_WEIGHT` on cached detections; set the weights in the plateau.
5. Regenerate the seven behind-server detection fixtures at 1280.
6. Tests for each intent (see validation.md); mutation-check them.
7. Re-try the behind-server ball-height rule; probe latency.
