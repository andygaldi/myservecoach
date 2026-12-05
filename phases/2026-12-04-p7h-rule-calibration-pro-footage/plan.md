# Phase P7h — Plan (piece 1)

1. Find footage; stop at step zero if the pros lack enough usable serves from an angle (done; see validation.md).
2. `tools/pro_serve_fixtures.py` streams one short window per serve at stride 2, mirrors left-handers, runs the pose and object models and writes both fixtures.
3. Hand-label phases from per-frame contact sheets; hold two serves per pro out of any fit.
4. Run `tools/left_right_check.py` on every fixture.
5. Extend `tools/analyze_angles.py` with `--labels/--fixtures/--detections`.
6. `tests/test_pro_footage.py`: fixtures and labels agree, mirrored serves pass the right-handed check, measuring reads the labeled frame and reports the one-frame error.
