# Phase P7m — Validation

## Definition of Done

| Check | How to verify |
|---|---|
| Both checks pass all 20 court-level pro serves at the frames the app picks and at the hand-labeled ones; the reach check flags most of the player's serves and the hand check flags some (exact counts are in the step-zero section below); Assessment shows both cues with or without a pro and in shadow swing; no pro profile holds them | `scripts/verify.sh backend` (`tests/test_serve_fundamentals.py`) |
| Thresholds in `rules.json` equal the bands the recorded numbers give | same, `test_rules_json_holds_the_bands_the_recorded_numbers_give` |
| Step-zero numbers reproduce | `python backend/tools/serve_fundamentals.py --data backend/tools/calibration_data/us_open_2024` (needs the git-ignored US Open files) |
| Lint | `cd backend && ruff check .` |

## Step-zero report

Read with the app's own phases (`detect_phases`): the trophy pose and contact frames the engine picks, the same ones Assessment scores. "Hand-labeled" is the same reading at the frame nearest the label. US Open readings are the body-placed events of `us_open_serves.py` on 3,336 serves from 87 pros with 10 or more serves.

| Reading (torso lengths, hitting wrist above the nose) | 20 court-level pro serves | The player's 18 serves | US Open pros' medians |
|---|---|---|---|
| Trophy pose | -1.09 to -0.73, median -0.91 | -0.35 to 0.02, median -0.10 | p10 -1.15, median -0.75, p90 -0.22 |
| Contact | 0.96 to 1.47, median 1.20 | 0.59 to 0.86, median 0.74 | not used (the lifter reads Alcaraz's contact hand 0.45 lower than his court clips) |

**Pass counts.**

| Check and bound | 20 pro serves | Player's 18 serves | US Open pros |
|---|---|---|---|
| Hand low, lab band `lte -0.22` (the 90th percentile, unwidened) | 20 at the app's frames, 20 labeled | 4 at the app's frames, 5 labeled | 78 of 87 |
| Hand low, shipped `lte -0.10` | 20, 20 | 9, 6 | 80 of 87 |
| Full reach, lab band `gte 0.95` (lowest pro serve, unwidened) | 20, 20 | 0, 0 | not read |
| Full reach, shipped `gte 0.85` | 20, 20 | 2, 1 | not read |
| Full reach with P7h's contact error (0.55): `gte 0.41` | 20, 20 | 18, 18 | not read |

Raw output of the shipped run: `serve_fundamentals.py` prints these and the margins; recorded numbers are in `backend/pros/standards/fundamentals.json`.

**Margins.**

| Check | P7h one-frame error (p90) | Phone-position shift (p95, worst of nine positions) | Margin used |
|---|---|---|---|
| Hand low | 0.117 | 0.136 | 0.117 (P7h's error; the phone shift is reported as a separate gate) |
| Full reach | 0.554 | 0.114 | 0.114 (the phone shift) |

## Perspective check

The dataset's skeletons (court axes, levelled) are seen by a pinhole camera on the grid 3, 5, 8 m behind the server by 0.8, 1.1, 1.5 m high, aimed at 1.0 m above the ground, with a skeleton unit taken as 1.42 m (a 1.85 m server is 1.3 units tall). Each reading is compared with the level orthographic reading the bands were fit on.

- Hand low: the median move is 0.018 torso lengths; the 95th percentile is 0.136 at the worst position (3 m and 1.5 m high, the closest and highest), over the 0.117 margin; the largest single move is 0.222. **This gate reads OVER.** Across all nine positions 1.1% of hand-low readings move more than 0.117; at the closest, highest position more than 5% do. The captain chose to keep P7h's widening and report this gate rather than widen the band to 0.136.
- Full reach: the median move is 0.014; the 95th percentile is under 0.114 at every position; the largest single move is 0.401.
- Full reach is at its margin by construction (the margin is this shift). Across all nine positions 1.1% of reach readings move more than the margin; at the worst single position it is 5% of serves. The mean move at every position is within 0.05 torso lengths, so the phone's position shifts few serves and does not push the readings one way.

## Where this differs from the approved plan

- **Full reach is not widened by P7h's measuring error.** The plan says "less measuring error". That error at contact is 0.55 torso lengths, which puts the floor at 0.41 and passes all 18 of the player's serves. The check uses the phone-position shift (0.114) as its margin; the floor is 0.85. The player's serves at 0.85 and 0.86 pass.
- **Hand low's widening removes some of its edge.** The 90th-percentile band (-0.22) flags 14 of the player's 18 serves at the app's frames. Widened by P7h's error to -0.10 it flags 9. The player's median reading is -0.10, so the player sits at the band's edge, and the check is minor for that reason.
- **The phone check is a separate gate, not part of the margin (captain's choice on review).** The plan's wording is kept for hand low: widened by P7h's measuring error only. The tool reports the phone-position shift against that margin; it reads OVER for hand low (0.136 against 0.117), so a phone standing close and high can move a few more readings than the margin covers.
- **The lab's lowest pro reach (0.95) reads 0.96 here**, taken at the contact frames the app picks.

## Known limitations

Two court-level pros for the reach band; one tour's worth of broadcast serves for the hand band; the perspective check assumes a pinhole camera and 1.85 m server.
