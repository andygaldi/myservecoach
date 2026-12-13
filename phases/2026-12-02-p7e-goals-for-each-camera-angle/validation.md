# Phase P7e — Validation

Measured on the 18 labeled behind-server serves (committed keypoint and detection fixtures), at the hand-labeled phase frame.

| Rule | Measured on good serves | Range shipped |
|---|---|---|
| Trophy elbow-to-torso angle (right hip, shoulder, elbow) | 46 to 93 degrees | 35 to 110 |
| Racket-drop toss height above the toss shoulder | 0.234 to 0.416 of frame height | 0.20 to 0.45 |
| Racket-drop toss left/right (ball x past the nose-to-hitting-shoulder span, signed) | -0.039 to 0.143 of frame width | -0.03 to 0.03 (the captain's literal range) |
| Racket-drop racket depth (lowest edge of the racket box minus hitting-shoulder height) | -0.058 to 0.005 at the labeled drop; -0.065 to -0.011 at the frame the engine picks (0.011 to 0.107 at trophy pose) | at most 0.04 |
| Contact shoulder angle (left hip, left shoulder, right shoulder) | 92 to 115 degrees | 80 to 125 |

## Departures from the captain's list

- **Toss left/right.** The captain chose the literal range, "above the eyes to above the hitting shoulder", for the ball's left/right place: the ball between the nose and the hitting shoulder in x, plus a margin of 0.03 of frame width (the metric `ball_outside_span_x`, read per frame). The good serves toss up to 0.143 past the hitting shoulder, so this range flags 13 of the 18 labeled racket drops, a cost the captain accepted; `test_toss_between_nose_and_hitting_shoulder_flags_most_of_the_good_serves_as_the_captain_chose` pins it, and no other behind-server rule fires on a good serve. It has not been checked on deliberate off-line tosses: the on-court check was not run (see the run notes).
- **Hitting elbow "behind the body" is not measured.** Behind depth cannot be seen from behind; the trophy goal measures only the angle between elbow and torso in the image.
- **"About 90 degrees" became a range of 35 to 110 degrees** in 2D (good serves 46 to 93), because the image angle of the elbow is a projection.
- **Contact "sideways" is read as shoulder tilt**, not body turn: the rule's angle is the hitting shoulder raised above the other, and a server square-on with that shoulder raised passes. The good serves read the shoulders near their widest at contact (0.077 to 0.106 of frame width). Body turn is not measured. The rule's message was reworded to what it measures.
- **Racket-drop depth is a racket-box reading**, not a body-depth reading: the lowest edge of the racket box at the racket drop against the hitting shoulder.
- **Not built:** racket on the hitting side or body (racket boxes sit 0.03 to 0.10 toward the non-hitting side of the nose on every good serve, and there is no footage with the racket elsewhere to set a bound; the captain chose to leave it out and file it for later, as MYS-67) and thoracic extension (a camera behind the server cannot see it; the captain asked to file it as a later goal, as MYS-68, and is unsure how to state it in degrees).
- **Dropped rule:** `behind_server_trophy_hitting_elbow_shoulder_line` measures a short, turning shoulder line from behind (shoulders read 0.024 to 0.093 wide at trophy pose) and is replaced by the elbow-to-torso rule. The two toss-arm trophy rules and the contact hip rule stay in Assessment but are not Set Goal goals.
- Known limit: one player, right-handed, flat serves, no faulty serve from behind; the ranges are shown not too tight, not shown to catch faults.

## Open side unchanged by the toss-ball pick

The sure-box preference in `pick_toss_ball` also feeds open-side release and the open-side toss goals, so both were re-measured with it on and off (`phase_score.py`, 1280 detector, the open-side clips still on disk: `serve_1` to `serve_4` and `ag_three_serves`, 38 labels): 1 miss of 38 either way (`serve_2` trophy pose, a known miss), every phase identical. The racket-drop toss height and front readings and the release timestamps of the 7 serves are identical with and without it (height 0.244 to 0.385, front -0.032 to 0.1). `vesa_slow_mo` and `alcaraz_serve_1` (two of the nine serves in P7d's envelope) are no longer on disk, so they were not re-measured; neither is footage the app records.

## Set Goal counts from behind

The chunk endpoint's `view` cannot move a count: `segment_serves_with_peaks` reads only the hitting side from the context, and `test_serve_count_does_not_depend_on_the_view...` runs all 11 behind-server clips through both views with identical peaks. The 11 count tests against ground truth (8 of 8 blocking clips right) are unchanged.

## Run notes

- Step zero: serve 3 of the four-serve clip read the toss 0.06 above the shoulder (a 0.27 box beside the hand beat the 0.88 ball); with the confidence preference it reads 0.32. All 18 now read 0.234 to 0.416.
- Each new rule also passes with no cue at the frames the engine picks (up to 0.13 s from the labeled ones), on all 18 serves.
- Backend tests fail on 3 cases with the preference disabled and pass with it.
- Live: the on-court iPhone session was not run, by the captain's choice. Still open: Set Goal from behind, an Assessment from each angle (also skipped in P7d), and a few deliberate off-line tosses. Scheduling them is left to the post-phase roadmap review.
- Fail-first: each new test was run once against code it should reject and failed (cue phrases removed: 3 fail; endpoint ignoring `view`: 2 fail; racket rule threshold -0.2: 36 fail; segmentation reading the view: 11 fail; racket metric not picking the most confident box: 1 fails; iOS with no `view` query item, no angle in the row subtitle, no angle saved and a catalog that ignores the angle: the catalog, service, history row and behind-server upload tests fail). Logs are in the task's evidence folder.
