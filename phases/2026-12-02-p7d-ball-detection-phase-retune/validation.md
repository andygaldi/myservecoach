# Phase P7d — Validation

Scored with `tools/phase_score.py`, stride 2, tolerances from the label files (behind-server
release widened to 0.15 s as `test_behind_server.py` does). Logs are in the task evidence folder.

## Phase placement (labels outside tolerance)

| Setting | Behind-server (72 labels, 18 serves) | Open-side (49 labels, 7 clips) |
|---|---|---|
| Develop: first ball box, 640, contact weights 0.5/0.5 | 0 (committed fixtures) | 7 |
| New detector + ball pick, weights 0.5/0.5 | 3 | 7 |
| New detector + ball pick, contact proximity weight 0.05 (shipped) | 0 | 7 |

- Full size alone adds two contact misses (`vesa_slow_mo` -0.21 s, behind 4-serve clip serve 3
  -0.10 s): the ball is found near the racket during the rise, so proximity pulled contact early.
  Proximity weights 0 to 0.12 all give the fewest misses; 0.15 and above add two.
- The seven known open-side misses all remain: no known miss closes. `alcaraz_serve_1` release
  moves from -0.33 s to +0.23 s (tolerance 0.075); its start and finish misses (-2.1 s, -1.4 s)
  and racket drop are unchanged, as are `serve_2` trophy and `vesa_slow_mo` trophy.
- Serve counts: `segment_serves` reads keypoints only, so counts do not depend on detections;
  the 11 behind-server count tests pass unchanged.

## Ball found at the racket-drop frame (rule inputs)

Open-side clips: 9 of 9 serves have a ball at full size, 5 of 9 at 640. Existing
`racket_drop_ball_height` / `racket_drop_ball_front` thresholds still hold, except
`ag_three_serves` serve 3 height 0.27 (range 0.28-0.40), a new borderline firing not recalibrated
here (no hand labels for it). Behind-server: 18 of 18 serves have a ball (8 of 13 before).

## Behind-server ball height: not added

Offset above the toss shoulder at the labeled racket drop over the 18 serves ranges from -0.12 to
0.42, with four serves near -0.11 (a ball far from where a tossed ball should be). A range wide
enough to pass every good serve flags nothing, so it does not calibrate.

## Latency (`goal_latency_probe.py`, fused pipeline, processor)

Fused pipeline, `ag_three_serves.MOV`, 4 s chunks (2 s chunks within 0.01x):

| Device | Stride | Input 640 | Input 1280 | Gate (1.5x) |
|---|---|---|---|---|
| cpu | 2 | 2.30x | 1.11x | fails at 1280 |
| cpu | 4 | 4.61x | 2.22x | passes |
| mps (detector) | 2 | not run | 3.27x | passes |
| mps (detector) | 4 | not run | 6.55x | passes |

Set Goal's chunk endpoint takes stride 2 by default, so on the processor the budget no longer
holds; `DETECTION_MODEL_DEVICE=mps` restores it (backend README updated). Not changed in code.

## Detection baseline

`tools/pose_benchmark_baselines/2026-12-02-111945.json` (stride 5, the seven open-side clips,
input 1280): ball found in 49% of frames overall; `serve_1` to `serve_4` 29%, 84%, 100%, 41%
against 7%, 16%, 7%, 14% in the 2026-07-03 baseline (input 640).

## Open

- New `pose_benchmark.py` detection baseline and an Assessment on a real iPhone from each angle
  were not run (device and a baseline run the captain should see before release).
