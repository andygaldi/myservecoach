# Phase P7e — Plan

1. `pick_toss_ball`: a box of confidence 0.5 or more outranks a fainter one (fixes the four-serve clip's serve 3).
2. `rules.json`: behind-server trophy elbow-to-torso, racket-drop toss height, racket-drop toss left/right (ball x outside the nose-to-hitting-shoulder span, with a 0.03 margin), racket-drop depth (new `racket_low_offset_y` metric: racket box's lowest edge against the hitting shoulder) and contact shoulder angle; the behind-server elbow-line rule is dropped.
3. `goal_cues.py`: a low and a high phrase per new rule.
4. `/v1/goal/session/chunk` takes `view`; goal validation and scoring use it.
5. iOS: `GoalDefinition.angle`, `GoalCatalog.goals(for:)`, angle picker on Set Goal, `view` query item, `GoalSession.recordingAngle`, angle on the summary, history row and detail.
6. Tests per intent (see validation.md).
