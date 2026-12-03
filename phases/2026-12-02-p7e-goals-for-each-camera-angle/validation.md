# Phase P7e — Validation

Measured on the 18 labeled behind-server serves (committed keypoint and detection fixtures), at the hand-labeled phase frame.

| Rule | Measured on good serves | Range shipped |
|---|---|---|
| Trophy elbow-to-torso angle (right hip, shoulder, elbow) | 46 to 93 degrees | 35 to 110 |
| Racket-drop toss height above the toss shoulder | 0.234 to 0.416 of frame height | 0.20 to 0.45 |
| Racket-drop toss left/right (ball x minus nose x) | -0.057 to 0.143 of frame width | -0.10 to 0.20 |
| Contact shoulder angle (left hip, left shoulder, right shoulder) | 92 to 115 degrees | 80 to 125 |

## Deviations from the captain's list

- **Toss left/right.** Read literally, "above the eyes to above the hitting shoulder" means the ball between the nose and the hitting shoulder in x. On the good serves the ball sits 0.04 to 0.14 beyond the nose on the hitting side in most serves, past the hitting shoulder, so the literal range would flag 13 of 18 good serves. The range above follows the good serves, anchored on the nose. Check it on deliberate off-line tosses at the on-court check.
- **Not built:** racket on the hitting side or body (racket boxes sit 0.03 to 0.10 left of the nose on every good serve, and there is no footage with the racket elsewhere to set a bound), racket-drop depth and thoracic extension (both are depth-axis motions that a camera behind the server cannot see). Each needs either footage or a second camera.
- **Dropped rule:** `behind_server_trophy_hitting_elbow_shoulder_line` measures a short, turning shoulder line from behind (shoulders read 0.024 to 0.093 wide at trophy pose) and is replaced by the elbow-to-torso rule. The two toss-arm trophy rules and the contact hip rule stay in Assessment but are not Set Goal goals.
- Known limit: one player, right-handed, flat serves, no faulty serve from behind; the ranges are shown not too tight, not shown to catch faults.

## Run notes

- Step zero: serve 3 of the four-serve clip read the toss 0.06 above the shoulder (a 0.27 box beside the hand beat the 0.88 ball); with the confidence preference it reads 0.32. All 18 now read 0.234 to 0.416.
- Backend tests fail on 3 cases with the preference disabled and pass with it.
- Live: one on-court iPhone session with Set Goal from behind, one Assessment from each angle, and a few deliberate off-line tosses. These belong to the captain.
