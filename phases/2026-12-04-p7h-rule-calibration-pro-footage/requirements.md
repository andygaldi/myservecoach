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
