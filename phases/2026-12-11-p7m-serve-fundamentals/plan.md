# Phase P7m — Plan

1. **Tool and step zero.** `backend/tools/serve_fundamentals.py`: read both checks with `detect_phases` on the pro fixtures and the player's labeled clips; read the US Open pros; the phone-position projection; band functions; `--write` for the recorded numbers.
2. **Rules.** Append the two rules to `rules.json`; set the thresholds from the tool (`-0.10`, `0.85`). Add `STANDARD_ONLY` to `app/engine/rules.py` and leave those rules out of `tools/pro_profile.py`, so the committed pro profiles do not change.
3. **Tests.** `tests/test_serve_fundamentals.py`; re-type the four existing tests that asserted the player's serves fire no cue (`test_behind_server.py`, `test_shadow_swing.py`).
4. **Docs.** This folder, the roadmap entry, the rule count in the roadmap's rule-variant notes.

## Margin rule

- Hand low (`lte`): `ceil2(p90 of US Open pro medians + margin)`, margin = P7h's measuring error (90th percentile of the pro serves' one-frame error). The phone-position shift (95th percentile of the reading's change, at the worst of the nine phone positions) is reported by the tool as a separate gate and does not widen this band.
- Full reach (`gte`): `floor2(lowest court-level pro reading - margin)`, margin = the phone-position shift. P7h's one-frame error is not used here: at contact the hand moves 0.2 to 0.6 torso lengths per sampled frame, so its 90th percentile (0.55) gives a floor of 0.41, below every one of the player's 18 serves (0.59 to 0.86), and the check could never fire. The 20 pro readings are taken at the frames the app picks, so they already include the app's own contact misplacement.

## Gate

`scripts/verify.sh backend`, `ruff check .`, the step-zero report, tests on the real fixtures each shown failing against broken code. `scripts/verify.sh ios` only if an app file changes: none does.
