# Phase P7g — Validation (scoring run, Dec 12)

The six clips are filmed with the iPhone Camera app and live in `backend/tools/calibration_data/p7g_court/` (gitignored). Their keypoints and detections are committed in `backend/tests/fixtures/p7g_court/` and `p7g_court_detections/`, made with `tools/left_right_check.py --write-fixtures --write-detections` (stride 2, the app's sampling). `python backend/tools/p7g_court_score.py` prints every reading below; `backend/tests/test_p7g_court.py` pins them.

## Clips and serve counts

| Clip | View | Filmed | Engine counts | Ground-truth row |
|---|---|---|---|---|
| `behind_right_flat_4serve` | behind | normal | 4 | 4 |
| `behind_right_tossleft_4serve` | behind | toss too far left | 4 | 4 (plan said 3) |
| `behind_right_tossright_4serve` | behind | toss too far right | 4 | 4 (plan said 3); serve 2 holds an aborted toss before the real one |
| `behind_right_racketacross_3serve` | behind | racket across at trophy pose | 3 | 3 |
| `open_right_flat_3serve` | open side | normal | 4 | 3, non-blocking: the first 5.5 s is camera set-up |
| `open_right_chestflat_3serve` | open side | chest kept flat | 4 | 4: the name says three, four serves are on the footage (checked frame by frame) |

The behind clips are shot from a diagonal behind-and-side position, not square behind. `left_right_check.py` flags three clips (a 0.00 s toss lead on a flat serve, the aborted toss, the set-up fragment); no flip frame in any clip.

## P7e toss left/right range (`behind_server_racket_drop_ball_left_right`, range -0.14 to 0.14 torso lengths)

| Clip | Serve 1 | Serve 2 | Serve 3 | Serve 4 |
|---|---|---|---|---|
| normal | 0.161 | 0.180 | 0.167 | 0.397 |
| toss left | -0.039 | -0.288 | -0.399 | no ball found |
| toss right | 0.568 | 0.767 | 0.898 | 0.901 |

The range flags 4 of 4 tosses right and 2 of 3 measurable tosses left, and also 4 of 4 normal serves: this player tosses right of the pros' range the range was fitted to. Deliberate right tosses read past every normal serve; the left toss that read -0.039 is inside the range. No rule change is made in this phase.

## MYS-67, racket across at trophy pose

Candidate reading: the racket box's centre height above the nose at trophy pose, in torso lengths.

- Exact trophy frame, normal serves (three clips): 0.46 to 0.80. Racket across: -0.36, from the one serve (of 3) with a racket box at that frame.
- One frame either side: normal serves read as low as -0.21 (the racket is already dropping); racket across reads -0.62 and -0.16.
- The 18 hand-labeled behind-server trophy poses read 0.04 to 0.86 within a frame of the label.

Verdict: it separates where a racket box exists at the exact frame, but coverage is 1 of 3 faulty serves and the engine's trophy frame can be a frame off, where the readings overlap. Not built. The horizontal reading (racket x minus nose x) does not separate (-0.37 to -0.56 across, -0.06 to -0.66 normal).

## MYS-68, chest, open side (`chest_to_the_sky`, degrees back, 15-degree target)

- Normal (3 real serves): 4.0, 3.7, 1.4.
- Chest flat (4 serves): -2.8, 0.2, 3.3, -0.6.

Medians differ by 3.9 degrees (the lab's reading error is 1.5), but the ranges overlap (3.3 against 1.4) and no serve nears 15. The goal as set does not separate the two; a different target needs more serves. This replaces the retired behind-view retry, per the approved open-only answer.

## Assessment of the two normal clips (P7d's check, backend half)

The same frames POSTed to `/v1/analyze` return all phases for every real serve in both clips. Cues the app would show: from behind, toss left/right and full reach on all four (hand low on serve 4); from the open side, trophy toss arm vertical on all three. The captain's import of each clip into the app's Assessment at home is the open check.

## Not run

Set Goal from behind on court (P7e), the deliberate tosses through the app, and the P7f screens and icon on the iPhone: the app was not used on court.
