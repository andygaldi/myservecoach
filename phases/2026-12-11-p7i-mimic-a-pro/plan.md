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

## Part 4 — Pro picker and match results (MYS-74)

1. `backend/tools/export_app_pros.py` writes `MyServeCoach/MyServeCoach/App/Resources/ProProfiles.json` (pro id, name, per view and phase the median skeleton) from `backend/pros/*.json`; `tests/test_export_app_pros.py` fails when the committed file is stale. Part 5 adds each included checkpoint's metric, target and match band per view (`goals`), because Set Goal lists targets before any serve is recorded; Assessment bands still return in each response.
2. `ProCatalog` reads that file. The Mimic picker (Pro 2D, Assessment workflow, beside the camera angle) lists Standard plus the pros with a profile for the angle. The pick is not saved across launches (Standard is the default each time); a pick the angle lacks counts as Standard. Part 5 shows the same picker in Set Goal.
3. `pro_id` goes on `/v1/analyze` only when a pro is picked. `CoachingResult.proComparison` decodes `pro_comparison`.
4. `ServeSession.proId`, `GoalSession.proId` (nil by default; part 5 sets the goal one) and `ServeResult.proComparisonJSON` persist the pick and each serve's comparison.
5. `ProSessionSummary` takes the median over the session's serves per checkpoint and grades it from the returned bands. The results header names the pro and counts matches; `AssessmentProSection` shows one row per checkpoint (your median, the target, the gap and its direction, the grade).
6. `ProSkeletonGeometry` scales the pro's phase skeleton to the player's torso and pins it at the player's mid-hip; `PhaseFrameOverlayView` draws it dashed. History rebuilds the same from the saved comparisons.
7. Tests: `ProMimicTests`, `CoachingServiceRequestEncodingTests`, `tests/test_export_app_pros.py`.

## Part 5 — Set Goal toward a pro (MYS-75)

1. The Mimic picker also shows in the Set Goal workflow. The goal list shows the pro's target under each goal the pro's profile covers, for example "Carlos Alcaraz: 33° (2° to 63°)". A goal the profile leaves out shows none.
2. A session sends `pro_id` on every chunk only when the pro has a target for the chosen goal (`VideoSourceSelectionViewModel.goalProId`); otherwise the goal is scored and spoken as Standard. `GoalSession.proId` saves the pick.
3. `score_segment` (`app/engine/scoring.py`): when the pro's profile includes the goal's rule, a pass is the reading inside the pro's match band, replacing the rule's own threshold, and a miss speaks the gap to the pro's median through `pro_gap_spoken_cue` (`goal_cues.py`): "Elbow 14 degrees lower than Alcaraz". Angles read in whole degrees, distances in torso lengths. The failing-joint cue is kept only on a miss.
4. Shadow swing keeps its goal subset: `validate_goal_rule_id` is unchanged, so goals that read the ball stay refused and unlisted.
5. Tests: `tests/test_set_goal_pro.py`, `tests/test_export_app_pros.py`, `tests/test_pro_layer.py` (a goal the profile lacks scores as Standard), `ProSetGoalTests`, `GoalSessionServiceTests`.

## Part 6a — Movement layer (MYS-84)

1. `app/engine/movement.py` places five events from the body with no ball or racket, so a shadow swing reads like a court serve: contact is the hitting wrist's highest frame; release is the last time before the toss wrist's peak that it rises past the nose; trophy pose is the front knee's deepest bend from release to contact; racket drop is the hitting forearm's furthest swing from vertical between trophy pose and contact; start is 0.4 s before release. An event that cannot be placed is None, and so is each event placed from it. The checkpoint detector (`phases.py`) is untouched.
2. Two stretches, start to trophy pose and trophy pose to contact, each resampled to 21 points, both ends included (`resample`, the interpolation `serve_movement.normalize` uses). A stretch the clip does not cover is left out, never guessed: a clip with less than 0.4 s before release has no start stretch.
3. Eight graded features read on the image with no 3D lifting: front and back knee angle, feet apart (ankle x gap over torso), trunk side lean, hips over the front foot (signed), toss arm from vertical, shoulder coil (the shoulder line's signed width over torso) and hip-shoulder separation (shoulder width minus hip width), plus the toss release to trophy pose time. Ankle rise and, after trophy pose, the hitting upper arm and elbow angle are returned with grade None. Racket drop to contact is not timed.
4. `tools/pro_movement.py` writes `views[view].movement` into each pro's profile from the serves not held out: per stretch and feature a median curve and a spread per point, the spread being the larger of the standard deviation and the measuring error (what one pose, 1/15 s, in time moves the reading; 90th percentile over serves); the pro's median moving skeleton per stretch (joints relative to the mid-hip, in torso lengths of the stretch's median torso); the time's median and spread (never below one pose). A point fewer than 5 serves read is null. Shelton's skeleton is stored right-handed, as his footage was mirrored before pose estimation.
5. `pro_comparison.movement` (`ProComparison.movement`, left out when the pro has no curves for the view): the placed events, and per stretch each feature's gap (RMS over points of player minus pro median; a signed time for the timing), the pro's spread over the same points, their ratio, the grade (1 or less match, up to 2 close, beyond off), the largest-gap point (index, fraction through the stretch, signed gap), and the pro's skeleton. `compare_to_pro` takes the segment's frames; `score_segment` passes them, so `/v1/analyze` and the goal chunk endpoint both carry it.
6. Step zero in `tools/pro_movement.py`: each pro's held-out serves grade match or close on every graded feature against their own profile, and at least 2 graded features grade off between the pros. A feature separates when each pro's median curve grades off against the other's profile, as part 2's checkpoint gate reads it; the looser either-direction count is printed beside it. Fewer than 2 prints STOP and exits 1; profiles are still written. The same report compares the body-placed events with the 20 hand labels and the current detector's release.
7. Tests: `tests/test_pro_movement.py`, and a case in `tests/test_pro_profile.py` for the positions tool keeping movement.

## Part 6a2 — Hitting arm and body lean

1. `app/engine/movement.py` gains four features in the behind view: hitting forearm from vertical, hitting elbow height (elbow minus shoulder height in torso lengths), body lean over the front foot (front ankle to nose, degrees from vertical, positive toward the image's left) and shoulder tilt (front minus back shoulder height in torso lengths). `Feature.drawn_in` names stretches where a graded curve is only drawn (the forearm after trophy pose); `Feature.trophy_graded` adds a trophy-pose grade.
2. Trophy-pose grade (`compare_trophy_pose`): the start stretch's last point against the pro's median and spread at that point, with 6a's ratios (match at 1 or less, close at 2 or less, off above). It rides in `pro_comparison.movement` as a second reading of the same feature with `point: "trophy_pose"` and no largest-gap point, so shadow swing gets it too. Elbow height is graded only this way; its curve is drawn.
3. Shoulder tilt stays drawn: `tools/shoulder_tilt_perspective.py` projects the US Open skeletons through a pinhole camera 3 to 8 m behind and 0.8 to 1.5 m high; depth is stretched 3 times as the lab did; the shift at trophy pose is up to 0.14 torso lengths at the median (0.24 at the 90th percentile, low close phone) against the pros' 0.08 spread. `SHOULDER_TILT_GRADED` turns it on only if that check passes.
4. `tools/pro_movement.py` rebuilds both profiles and step zero reads the trophy-pose readings beside the curves.
5. No change to `rules.json`, the checkpoints, Standard cues, Lite or responses without a pro.
6. Tests: `tests/test_pro_movement.py`.


## Part 7 — US Open pros (MYS-97)

1. `backend/tools/us_open_pros.py` reads the 2024 US Open dataset through `us_open_serves.py` (levelled behind-the-server projection, left-handers mirrored) and writes one `backend/pros/<pro_id>.json` per pro with 30 or more grade-3 serves that read cleanly (keypoint file present, arm labels not swapped, no knee folded past 60 degrees). A pro that already has a court-level profile (Alcaraz) is left as it is: court footage reaches before the toss, which the dataset's does not.
2. Positions: only the 5 checkpoints that agreed with Alcaraz's court-level clips in MYSE-74 (`AGREED_RULES`): release toss arm straight, release toss hand-eye height, trophy toss arm straight, trophy toss arm vertical, contact shoulder angle. Trophy hitting elbow-to-torso and contact left hip angle are left out. Bands are `pro_profile.make_bands`; the one-frame error is read at the dataset's 60 poses a second (1/30 s).
3. Movement: part 6a's `place_events` and features on the same projection, over `release_to_trophy_pose` and `trophy_pose_to_contact` (`movement.RELEASE_STRETCHES`). No start stretch: 117 of 3,336 US Open clips cover the 0.4 s before the toss. `release_to_trophy_pose` is new in the engine: a stretch from the release to trophy pose, resampled to 21 points like the others; features that part 6a2 grade at trophy pose are graded there too, and the release to trophy pose time rides on it (`movement.timing_stretch`). A court-level profile still carries the time on `start_to_trophy_pose`.
4. Every fifth serve (file-name order) is held out of every number and graded against its own profile in the report.
5. Credit: each profile has a `credit` block (dataset, authors, paper, URL, licence); `export_app_pros.py` ships it as one line, and the Mimic picker shows "Compared from the toss release on. Data: ..." under a dataset pro's name. The picker lists Shelton and Alcaraz first, then the dataset pros by name.
6. Tests: `tests/test_us_open_pros.py`, a case in `tests/test_export_app_pros.py`, and `ProMimicTests` in the app.

## Part 6c — Set Goal: move like a pro (MYS-96)

1. Goal ids are `move_like_<stretch>` (`app/engine/movement_goals.py`), scored from the pro comparison's movement section, not from one rule. They need a pro whose profile holds the stretch for the view, else the chunk endpoint returns 400. `ServeContext.racket` and a `racket` query parameter on `/v1/goal/session/chunk` say a shadow swing is made with a racket; without it trophy pose to contact is refused (racket drop is not found without one, MYS-88). A court session always reads both stretches.
2. A pass is every graded feature of the stretch graded match (the movement layer's ratio of 1 or less): curves, the trophy-pose readings and the release to trophy pose time. A miss names the graded feature with the largest gap over the pro's own spread, worded by which way the gap points ("Knees bend later than Alcaraz", "Back foot comes in earlier than Alcaraz"); a stretch the clip did not cover, or with no graded feature read, is unmeasured and says to start recording a second before the toss. The goal's phase is where the stretch ends (trophy pose, or contact).
3. `tools/export_app_pros.py` adds each view's `movement_stretches` to `ProProfiles.json`, so the goal list names the targets before any serve is recorded.
4. App: with a pro picked, the Set Goal list leads with its "Move like <surname>, <stretch>" goals (`ProCatalog.movementGoals`). In a shadow swing a Racket in hand switch (not saved, like the swing) adds trophy pose to contact. The chunk result now decodes `pro_comparison`, so the replay plays the pro's skeleton beside the clip for every pro-scored goal (part 6b showed the user alone there); `GoalAttemptRecord.proComparisonJSON` keeps it for history. A "Move like" session opens the replay of its last swing when the summary appears.
5. Tests: `tests/test_move_like_goal.py`, a case each in `tests/test_goal_session_endpoint.py` and `tests/test_export_app_pros.py`, and `MoveLikeGoalTests` in the app.

