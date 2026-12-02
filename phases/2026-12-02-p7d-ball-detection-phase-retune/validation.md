# Phase P7d — Validation

Scored with `tools/phase_score.py` (stride 2, real pose model and detector; behind-server release
at `BEHIND_RELEASE_TOLERANCE` 0.15 s, shared with `tests/test_behind_server.py`; every other phase
at its label-file tolerance).

## Phase placement (labels outside tolerance)

| Setting | Behind-server (72 labels, 18 serves) | Open-side (49 labels, 7 clips) |
|---|---|---|
| Develop: first ball box, input 640, contact weights 0.5/0.5, fresh detections | 2 (3-serve clip serve 3: racket drop +0.43 s, contact +0.54 s) | 7 |
| Full size + ball pick, contact weights 0.5/0.5 | 3 | 7 |
| Full size + ball pick, contact proximity weight 0.05 (shipped) | 0 | 7 |

- The committed detection fixtures predate this change and were made with other yolo11n weights
  than a fresh download gives, so the develop row is run on fresh detections.
- Contact proximity weight sweep (misses summed over both corpora, full size): 0.5 gives 10;
  0.3, 0.2, 0.15 give 9; 0.12, 0.1, 0.05, 0 give 7, all of them the open-side known misses. Full
  size alone adds contact misses on `vesa_slow_mo` (-0.21 s) and the 4-serve clip's serve 3
  (-0.10 s), because the ball is found near the racket during the rise and pulled contact early.
- The seven known open-side misses all remain: no known miss closes. `alcaraz_serve_1` release
  moves from -0.33 s to +0.23 s (tolerance 0.075); its start and finish (-2.1 s, -1.4 s) and
  racket drop, `serve_2` trophy and `vesa_slow_mo` trophy and contact are unchanged or still out.
- Serve counts: `segment_serves` reads keypoints only, so the 11 behind-server count tests pass
  unchanged. Set Goal's chunk endpoint also crops the pose model with the detector's person box,
  so full size can move its keypoints and counts; that path's counts were not re-measured.

## Ball found at the racket-drop frame (rule inputs)

Ball picked: nearest the toss hand among boxes above the toss shoulder. Open-side clips: ball for
9 of 9 serves at full size (5 of 9 at 640). Behind-server: ball for 18 of 18.

At full size P5's open-side ranges rejected good calibration serves: height (0.28 to 0.40) on
`ag_three_serves` 1 and 3 (0.2755, 0.2715) with `ag_three_serves` 2 and `alcaraz_serve_1` at the
floor; front (-0.01 to 0.12) on `serve_1` (-0.03, also at 640), `serve_3` (-0.032). The captain
chose to refit both on all nine measured serves with P5's margins (height +-0.03, front +-0.02):

| Rule | Envelope over 9 serves | Range |
|---|---|---|
| `racket_drop_ball_height` | 0.2715 to 0.385 | 0.24 to 0.42 (was 0.28 to 0.40) |
| `racket_drop_ball_front` | -0.032 to 0.1005 | -0.05 to 0.12 (was -0.01 to 0.12) |

Unmeasured: whether the looser ranges still catch a real toss fault (no faulty-serve footage).

## Behind-server ball height: not added

With the shoulder limit, offset above the toss shoulder at the labeled racket drop over the 18
serves is 0.23 to 0.42 on 17 serves and +0.06 on one (the 4-serve clip's serve 3, where the
nearest box above the shoulder is not the tossed ball). A range passing all 18 good serves would
have to start near 0.05 and span 0.4, so it would flag almost nothing; not added.

## Latency (`goal_latency_probe.py`, fused pipeline, `ag_three_serves.MOV`, 4 s chunks)

| Device | Stride | Input 640 | Input 1280 | Gate (1.5x) |
|---|---|---|---|---|
| cpu | 2 | 2.30x | 1.11x | fails at 1280 |
| cpu | 4 | 4.61x | 2.22x | passes |
| mps detector, pose on cpu (shipped default) | 2 | not run | 2.25x (2 s chunks), 2.56x (4 s) | passes |
| mps detector, pose on cpu (shipped default) | 4 | not run | 5.30x (2 s), 4.83x (4 s) | passes |

The shipped default moves only the detector to the GPU; pose stays on the processor. An earlier
run put pose on `mps` too (3.27x at stride 2) and overstated what ships. The probe's
`--pose-device cpu` measures the shipped split.

Set Goal's chunk endpoint takes stride 2 by default, so on the processor alone the budget no
longer holds. The captain chose to use whichever GPU the host has: `default_detection_device`
picks `cuda`, then `mps`, else the processor, unless `DETECTION_MODEL_DEVICE` is set. The `cuda`
branch is unmeasured (no NVIDIA host); P17 moves both models to TensorRT on a Jetson. Docker on a
Mac has no GPU and stays at 1.1x at stride 2.

## Detection baseline

`tools/pose_benchmark_baselines/2026-12-02-111945.json` (stride 5, the seven open-side clips,
input 1280): ball found in 49% of frames overall; `serve_1` to `serve_4` 29%, 84%, 100%, 41%
against 7%, 16%, 7%, 14% in the 2026-07-03 baseline (input 640).

## Open

- Assessment on a real iPhone from each angle: skipped by choice; the labeled-clip scoring and simulator tests stood in for it.
- The `cuda` detector path (NVIDIA / Jetson) is unmeasured.
