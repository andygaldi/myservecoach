# Phase P7j — Requirements (shadow swing)

## Goal

Let a player practise the serve motion at home, with no ball, and still get Pro 2D feedback in Assessment and Set Goal: trophy pose, racket drop and contact. Rules that read the ball, and the release phase the ball sets, are left out.

## Scope

- A new Pro 2D setup choice, **On court** / **Shadow swing**, beside the camera angle, for Assessment and Set Goal, recorded or imported. It is saved with each session (`swingKind`, default on court).
- Backend: `ServeContext.swing` (`court` or `shadow`); `/v1/analyze` takes `swing` in the body and `/v1/goal/session/chunk` takes it as a query parameter. In shadow mode the engine ignores every ball box, does not report release and skips every rule that reads the ball or release.
- Which rules a shadow swing skips is derived, not flagged: a rule on the release phase, or one whose metric is a ball metric (`ball_offset_x`, `ball_offset_y`, `ball_outside_span_x`, raw or in torso lengths). A new ball rule is skipped without editing a list.
- Checks kept: open side 5 of 9 (3 at trophy pose, 2 at contact; its two racket drop rules both read the ball, so the open side has no racket drop check yet); behind the server 6 of 10 (3 at trophy pose, racket depth, 2 at contact).
- Set Goal: open side offers 5 of 9 goals, behind the server 3 of 5. A ball or release goal sent with a shadow swing is refused with 400.
- Wording in shadow mode: "Swing N", "N swings analyzed", "Nice swing — goal met!", "good swing!", and "Shadow swing" beside the camera angle on results, goal screens and history. The setup shows "No ball needed. Mime the toss with your other arm." under the choice.
- MYS-80 folded in: a goal that cannot be read (its phase not found, or the racket, ball or a joint not seen) is no longer spoken as met. It is spoken as what was not seen, counts as not passed, and shows a question mark in the attempt list.

## Decisions

- From the shadow-swing plan: ball boxes are ignored outright in shadow mode; release is still found from the tossing hand inside phase detection, where it bounds the trophy pose search, but is not reported; the swing counter does not change; tossing-arm checks at trophy pose stay; a racket is optional (only behind-server racket depth reads one).
- From the captain's answers: home clips are filmed before shipping (one per angle), and the scoring part gets careful review.
- From the post-P7h roadmap review: build now as P7j for both angles; the open side has no racket drop check until a ball-free one is calibrated (P7h could not, for lack of side-on footage; search MYS-76).

## Out of scope

Lite mode; a ball-free open-side racket drop check; any change to court scoring, phase detection or the swing counter.
