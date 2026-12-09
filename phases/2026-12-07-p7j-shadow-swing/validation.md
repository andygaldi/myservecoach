# Phase P7j — Validation

## Definition of Done

| Check | How to verify |
|---|---|
| Shadow scoring, checks kept per angle, goal refusals, unreadable goals not met | `scripts/verify.sh backend` (`tests/test_shadow_swing.py`, `tests/test_goal_session_endpoint.py`) |
| Setup choice, goal list, saved field, requests, swing wording | `scripts/verify.sh ios` (`ShadowSwingTests`) |
| Court results unchanged | Phase and count scoring on both labeled corpora, and `/v1/analyze` court responses on every committed fixture, identical at develop and at this branch |
| Corpus shadow clips | Both count 3 swings in shadow mode; the practice swing's trophy pose, racket drop and contact land on the frames read from the footage; no release, no ball cue |
| Home clips | Two clips per angle (on court mostly with a racket, indoors with no racket), four swings each; every clip counts 4 in shadow mode (blocking rows in `segmentation_count_ground_truth.json`); trophy pose and contact land on the right poses, and racket drop may land early on swings without a racket (shipped as built, fix on the roadmap) |
| iPhone | One Set Goal shadow session at home on the captain's iPhone |

## Run notes

- Captain's four clips (`home_shadow/`): on court mostly with a racket and indoors with no racket, from each angle, four swings each. All four count 4 in shadow mode and in court mode (no ball is found in any). Court-mode rows are blocking at 4 too, since they use the same counter. `left_right_check` reports FAIL on the open-side indoor clip: swing 3 has no toss-arm lead (the tossing-arm mime was weak); the count is unaffected. Phases: all 16 swings give trophy pose, racket drop and contact in that order with no release (output kept with the builder's evidence); the home-clips proof read phase frames for six swings: trophy pose and contact sit on the right poses, and racket drop is right wherever the arm visibly drops. On two racket-free indoor swings (open side swing 4, behind server swing 1) racket drop is placed almost on trophy pose, before any visible drop of the arm, so racket drop is unreliable without a racket; trophy pose and contact stay right.

- Corpus practice swings, shadow mode: open side trophy pose 19.20 s, racket drop 19.47 s, contact 19.67 s; behind the server 10.20 s, 10.87 s, 11.00 s. All three swings in each clip counted.
- Ball boxes matter once in the corpus: on behind-server swing 3 a ball box near the racket moves contact from 31.13 s to 31.07 s when kept. Shadow mode ignores it.
- The behind-server racket depth check reads the practice swing as passing in torso lengths. The plan's figure (-0.079 against a 0.04 limit) was in frame heights before P7h moved distance rules to torso lengths.
- MYS-80 also changes court Set Goal: on the open-side corpus clip, the practice swing (ball held in hand) used to say "Nice serve — goal met!" for the toss height and toss placement goals; it now says "Couldn't see the ball — keep it in view." Court Assessment results do not change.
- Rule-variant layout: P7j adds no rule variants. Shadow mode is a filter over the existing per-view rules (skip what reads the ball or release), so no rule is copied. The captain chose to reword the roadmap: the first phase that adds a rule variant picks the layout.
- The Swing choice is not saved across launches: the app opens on On court each time (captain's choice after review), so a player back on court does not score real serves as shadow swings.
- The setup choice reads "On court" and "Shadow swing"; "On court" matches the hint text and reads better beside the camera angle than "Court".
