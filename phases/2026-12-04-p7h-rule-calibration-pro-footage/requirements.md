# Phase P7h — Requirements (piece 1: pro footage and measuring)

## Goal

Evidence for rule calibration from real pro serves, with no change to the app.

## Scope

- Committed keypoint and detection fixtures for pro serves filmed from behind the server.
- Hand-labeled phases (release, trophy pose, racket drop, contact) in `backend/tools/pro_phase_labels.json`, each serve recording pro, source link, date, frame rate, mirrored flag, serve type, and held-out flag.
- Left-handers are mirrored before pose estimation, so the model reads them right-handed and joint names are not swapped a second time.
- `tools/analyze_angles.py` measures any label file, view and fixture set: every rule's reading in its own units and in torso lengths, the measuring error from one sampled frame either side, ranges per pro, and candidates for two new checks.
- A step-zero report in `validation.md`.

## Decisions from the captain

- Pro pool: six pros (Alcaraz and Shelton deep, four more shallow).
- Chest-up check: behind view only.
- Pro calibration is behind-only after no side-on footage was found; the wider search is MYSE-57.
- Careful review applies to piece 2 only.

## Out of scope

Threshold changes, new rules, any iOS or runtime change (piece 2).

# Piece 2 — Requirements (recalibrated rules)

## Goal

Re-set the rules to the pros' spread and move distance rules to torso lengths. Careful review.

## Decisions from the captain

- Pro pool: six pros. Not met: only Alcaraz and Shelton were built in piece 1 (see validation.md).
- Chest up: behind view only. The captain chose to measure the plan's reading and add the goal now only if it works. Measured: it does not separate the pros from the measuring error, so no rule is added and the goal stays in the backlog (see validation.md, "Chest up from behind").
- Ranges come from pros; the captain's own serves may be flagged more often than before.

## What the footage allows (differences from the approved plan)

- 19 rules exist: 9 open-side, 10 behind-server. Pro footage is behind-view only, so the 9 open-side rules and every ball reading cannot be re-fitted; their distance readings are converted to torso lengths.
- A rule is re-fitted only when at least 10 fitted pro serves read it (7 behind-server rules).
- Toss left/right cannot be re-scored on pros: the ball was found in 1 of 20 pro serves. It is converted and its P7e choice stands.
- The open-side racket drop check that needs no ball is not added: no open-side pro serve and no open-side racket drop frame exists to set it from. Wider footage search: MYSE-57.

## Out of scope

Phase detection, Lite mode, new goals, any pro profile (P7i).
