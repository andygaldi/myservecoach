# Phase P7i — Plan

Parts, built in order (see `specs/roadmap.md`): 1 roadmap edit (done), 2 profiles, 3 engine pro layer, 4 picker and results, 5 Set Goal toward a pro, 6 movement (6a layer, 6b replay, 6c move-like goal), 7 US Open pros.

## Part 2 — Profiles behind the server

1. `tools/pro_profile.py` measures every behind-server rule at each labeled serve's phase frame with `analyze_angles.measure_fixtures` (the value in the form the rule scores in, plus the one-frame error). Left-handers' fixtures were mirrored before pose estimation, so they already read right-handed and joints are not swapped again; the profile records the mirrored flag.
2. Per pro and rule, from the serves not held out only: sample size, median, spread (standard deviation), and the one-frame measuring error (90th percentile, as `one_frame_error_p90` defines it). A held-out serve shapes no number in the profile.
3. Match band: median ± max(spread, error). Close band: median ± twice that. Angles clip to 0 to 180. A band is therefore never narrower than the measuring error.
4. Included flag: true when at least `MIN_PROFILE_SERVES` (5) fitted serves read the rule. The 2 ball rules and racket depth are read by too few fitted serves and are not included.
5. Median skeleton per phase: each fitted serve's joints at the labeled frame, relative to the mid-hip, divided by torso length (x scaled by the frame aspect as `angle_xy` does); per-joint median.
6. Held-out serves are graded against their own pro's profile (match, close, off) and reported, not fitted.
7. Step zero: a checkpoint separates the pros when both included it and each pro's median falls outside the other's match band, so picking the other pro would change the grade of a pro's typical serve (the roadmap preview's own reading). The stricter count, where match bands may not overlap at all, is reported beside it. Fewer than `MIN_SEPARATING` (2) separating checkpoints means stop: the report says STOP and the exit code is 1; profiles are still written.
8. Output: `backend/pros/<pro_id>.json`, with each view's footage dates, counts, rules and skeleton under `views[<view>]`; a run for one view merges into the file and leaves other views as they were; and the step-zero report in `validation.md`.
9. Tests: `tests/test_pro_profile.py`.

## Part 3 — Engine pro layer (MYS-73)

1. `ServeContext.pro` (a pro id or None). `app/engine/pros.py` loads `backend/pros/<pro_id>.json` at import, owns `grade`/`in_band` (the profile tool imports them), validates a pro (`UnknownPro`, a 400 for an unknown id or one with no profile for the context's view) and builds the comparison.
2. `pro_id` on `AnalyzeRequest` and as a query parameter on `/v1/goal/session/chunk`; both validate before doing work, like the goal view check.
3. `AnalyzeResponse.pro_comparison` and `GoalChunkResult.pro_comparison`: pro id, name and per included checkpoint rule id, phase, metric, measured value (rule's own form, so torso lengths for distances), target (the pro's median), match and close bands, grade, gap (measured minus target) and direction (below, within or above the match band). Passing checkpoints are included. Without a pro the field is left out of the JSON, so a Standard response is unchanged.
4. The comparison walks `rules.active_rules(view, swing)`, the same list `evaluate_rules` uses, so a shadow swing keeps skipping the release and ball checks. A checkpoint whose phase or joints were not seen is left out.
5. Rule-variant layout: see the roadmap's P7i note. No rule is copied; the pro is a lookup layer. `Dockerfile` copies `pros/`.
6. `tools/pro_engine_grades.py` grades the held-out serves through `score_segment` with a pro set.
7. Tests: `tests/test_pro_layer.py`, `tests/test_pro_engine_grades.py`.
