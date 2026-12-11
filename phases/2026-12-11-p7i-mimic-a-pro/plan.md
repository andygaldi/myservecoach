# Phase P7i — Plan

Parts, built in order (see `specs/roadmap.md`): 1 roadmap edit (done), 2 profiles, 3 engine pro layer, 4 picker and results, 5 Set Goal toward a pro, 6 movement (6a layer, 6b replay, 6c move-like goal), 7 US Open pros.

## Part 2 — Profiles behind the server

1. `tools/pro_profile.py` measures every behind-server rule at each labeled serve's phase frame with `analyze_angles.measure_fixtures` (the value in the form the rule scores in, plus the one-frame error). Left-handers' fixtures were mirrored before pose estimation, so they already read right-handed and joints are not swapped again; the profile records the mirrored flag.
2. Per pro and rule, from the serves not held out: sample size, median, spread (standard deviation), and the one-frame measuring error (90th percentile, as `one_frame_error_p90` defines it).
3. Match band: median ± max(spread, error). Close band: median ± twice that. Angles clip to 0 to 180. A band is therefore never narrower than the measuring error.
4. Included flag: true when at least `MIN_PROFILE_SERVES` (5) fitted serves read the rule. Ball rules read in 1 of 20 pro serves and are not included.
5. Median skeleton per phase: each fitted serve's joints at the labeled frame, relative to the mid-hip, divided by torso length (x scaled by the frame aspect as `angle_xy` does); per-joint median.
6. Held-out serves are graded against their own pro's profile (match, close, off) and reported, not fitted.
7. Step zero: a checkpoint separates the pros when both included and their match bands do not overlap. Fewer than 2 separating checkpoints means stop (non-zero exit, report says stop).
8. Output: `backend/pros/<pro_id>.json`, and the step-zero report in `validation.md`.
9. Tests: `tests/test_pro_profile.py`.
