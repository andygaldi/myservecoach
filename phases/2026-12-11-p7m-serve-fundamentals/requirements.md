# Phase P7m — Requirements (serve fundamentals, behind the server)

## Goal

Two serve fundamentals that nearly every pro shares and the player misses, as Standard checks from behind the server. Assessment shows both like every Standard cue, with or without a pro, and in shadow swing. Lite, the open side and Set Goal do not change (Linear MYS-99).

## Scope

- Two `behind_server` rules in `backend/rules.json` on the existing `y_diff_torso` metric: the hitting wrist (`right_wrist`) against `nose`, in torso lengths. Both read the body only, so shadow swing keeps them (`skipped_in_shadow` skips only release and ball rules).
  - `behind_server_trophy_hitting_hand_low`: trophy pose, `lte`, severity minor. "Let your hitting arm rise with your legs: keep the hand low as your knees bend most."
  - `behind_server_contact_full_reach`: contact, `gte`, severity major. "Reach up to full extension at contact."
- Bands. Hand low: the 90th percentile of the 2024 US Open pros' medians (87 pros with 10 or more serves), widened by the measuring error as P7h widened its checks. Full reach: the lowest of the 20 court-level pro serves, less a margin. The reach band comes from the court-level serves because the US Open lifter puts Alcaraz's contact hand 0.45 torso lengths lower than his court clips; the hand band comes from the US Open pros because Alcaraz's two readings agree there.
- `backend/tools/serve_fundamentals.py` reads both checks with the app's own phases on the 20 labeled pro serves and the player's 18 labeled serves, reads the US Open pros with `us_open_serves.py`, derives the bands, and runs the perspective check. `--write` records the numbers in `backend/pros/standards/fundamentals.json`.
- Perspective check: a phone 3 to 8 m behind and 0.8 to 1.5 m high must move each reading less than its band's margin.
- No pro profile carries the two rules (`STANDARD_ONLY`): a pro never grades them.

## Decisions from the captain (MYSE-109)

- Show the fundamentals in the assessment "as appropriate": they are Standard cues, so they show with or without a pro.
- Both checks are in one phase, behind the server, and the phase gets a careful review.

## Interpretation calls

- Margins are in plan.md and validation.md: the plan's "widened by measuring error" is applied as the larger of P7h's one-frame error and the phone-position shift for hand low, and as the phone-position shift alone for full reach, because P7h's error at contact (0.55 torso lengths) would put the floor under every serve the player makes.

## Out of scope

Lite; the open side; Set Goal (the iOS goal list is unchanged); shoulder tilt, leaning left at trophy pose, front knee bend at trophy pose, back leg straight at contact and trunk lean at contact (measured, not fundamentals); any change to pro profiles, checkpoints or the movement comparison.
