# Phase P7k part 1 — Validation

## Definition of Done

| Check | How to verify |
|---|---|
| Tool and tests pass; lint clean | `scripts/verify.sh backend`; `cd backend && ruff check .` |
| Standards file regenerates | `python backend/tools/pro_timing_standards.py --data backend/tools/calibration_data/us_open_2024` |
| Step-zero report | `python backend/tools/pro_timing_standards.py --data ... --check-labels` |
| Tests fail on broken code | Each new test shown failing against a broken tool, in the run notes below |

## Step-zero report

**Serves.** 3,336 of the 3,872 top-grade US Open serves read (MYSE-74's reader). Pinpoint: 965 men's and 1,362 women's serves, 28 and 41 pros with 10 or more, the 69 MYSE-81 counted. Late: 510 men's serves (15 pros) and 79 women's (2 pros). 325 serves start with the feet already together, 45 never bring them together and 50 have unreadable feet; they join neither style.

**Women late has no band.** Two pros are two people's habits. A band needs 5 pros (`MIN_PROS_PER_BAND`), so the file keeps that group's counts and no numbers. Part 2 decides what a late-gathering woman is graded against.

**Error against hand labels.** Each labeled serve is measured on its hand-labeled events and on events placed from the body (the 2D form of `us_open_serves.serve_events`; the racket drop is the app's detector with no ball). The error is the difference, in seconds, absolute values. The 20 pro serves are clips at 60 fps; the 18 player serves at 30 fps, so one frame is 0.017 s and 0.033 s.

| Measure | Pro 20: median / p90 / max | Player 18: median / p90 / max |
|---|---|---|
| Back foot arrival | 0.011 / 0.036 / 0.041 (15 serves) | 0.004 / 0.049 / 0.071 (17) |
| Release to trophy pose | 0.068 / 0.166 / 0.216 | 0.017 / 0.066 / 0.107 |
| Trophy pose to racket drop | 0.067 / 0.280 / 0.297 (18) | 0.062 / 0.112 / 0.133 |
| Release to contact | 0.040 / 0.155 / 0.206 | 0.033 / 0.094 / 0.140 |
| Shoulders start before contact | 0.015 / 0.045 / 0.093 | 0.005 / 0.046 / 0.071 |
| Shoulders start minus leg drive start | 0.038 / 0.070 / 0.133 | 0.035 / 0.077 / 0.105 |

Release is the weakest event on 2D keypoints (pro p90 0.119 s, against 0.04 to 0.07 s MYSE-74 measured on lifted 3D skeletons), and the racket drop detector is the weakest of all (pro p90 0.277 s). Back foot arrival and the shoulder start do not read the weak events and stay within 0.05 s at p90. Where a measure's p90 error is wider than its pro band, the band says little; part 2 should weigh that. The standards themselves are read on the US Open's 3D events, not on these 2D placements.

**Do the tours differ beyond that error?** Men minus women, pinpoint, against the pooled p90 error:

| Measure | Median gap | Band edges (low / high) | p90 error | Verdict |
|---|---|---|---|---|
| Back foot arrival | -0.033 | -0.024 / +0.150 | 0.038 | median within error; upper edge beyond |
| Release to trophy pose | -0.166 | -0.277 / -0.157 | 0.124 | beyond error |
| Trophy pose to racket drop | +0.100 | +0.028 / +0.175 | 0.230 | within error |
| Release to contact | -0.091 | -0.150 / -0.143 | 0.140 | median within error; both edges beyond |
| Shoulders start before contact | +0.021 | +0.045 / +0.343 | 0.048 | median within error; upper edge beyond |
| Shoulders start minus leg drive | +0.033 | -0.243 / +0.083 | 0.077 | median within error; lower edge beyond |

Yes for release to trophy pose, and on band width for four more. Men run faster from release to trophy pose and release to contact. The split by tour stays.

## Run notes

- Standards regenerated with `python backend/tools/pro_timing_standards.py --data <us_open_2024> --check-labels`. The shipped file is `backend/pros/standards/timing.json`: numbers, definitions and the CC BY 4.0 credit; no skeletons or dataset rows.
- Tests: `tests/test_pro_timing_standards.py`, 13 tests. Each was shown failing against broken code: percentiles 5 to 95 (bands), `PINPOINT_SECONDS` 0.4, `FEET_TOGETHER_TORSO` 0.2, contact taken as the wrist's lowest point, `MIN_PROS_PER_BAND` 1, `POSE_SECONDS` 0.01, and the shoulder start taken at its widest instead of its narrowest. Then 10 passing runs in a row.
- `scripts/verify.sh backend`: 613 passed, 3 skipped. `ruff check .` clean. iOS untouched.
- Of the player's 17 serves with a back foot arrival, 15 are pinpoint and 2 late at the 0.3 s split. MYSE-81 called all 17 pinpoint.
