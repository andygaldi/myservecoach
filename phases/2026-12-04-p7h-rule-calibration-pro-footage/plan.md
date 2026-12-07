# Phase P7h — Plan (piece 1)

1. Find footage; stop at step zero if the pros lack enough usable serves from an angle (done; see validation.md).
2. `tools/pro_serve_fixtures.py` streams one short window per serve at stride 2, mirrors left-handers, runs the pose and object models and writes both fixtures.
3. Hand-label phases from per-frame contact sheets; hold two serves per pro out of any fit.
4. Run `tools/left_right_check.py` on every fixture.
5. Extend `tools/analyze_angles.py` with `--labels/--fixtures/--detections`.
6. `tests/test_pro_footage.py`: fixtures and labels agree, mirrored serves pass the right-handed check, measuring reads the labeled frame and reports the one-frame error.

# Piece 2 — Plan

1. `app/engine/angles.py` gains `torso_length`; `app/engine/rules.py` gains a `_torso` form of each distance metric (the old names stay computable so saved results replay with their old numbers).
2. `tools/analyze_angles.py` reports each rule in the form it scores in, the one-frame error (median, 90th percentile, max) and a pro-fitted range (`fit_pro_range`: the fitted serves' spread, each side widened by the 90th-percentile error, held-out serves checked, widened to the largest error if one falls outside).
3. `rules.json`: the 8 distance rules move to torso lengths. The 7 behind-server rules that at least 10 fitted pro serves read take the pro-fitted range. Rules without enough pro data are converted, not re-fitted.
4. iOS: the overlay geometry and the caption formatter read the `_torso` metrics. The goal catalog is keyed by rule id and does not change.
5. Tests: every labeled and held-out pro serve passes the fitted rules; the nine open-side toss serves still pass in torso lengths; the captain's flags per rule are recorded in validation.md, not pinned.
