# Phase P7j — Plan

1. Backend engine: `Swing` in `app/models.py`; `ServeContext.swing`; `rules.skipped_in_shadow` and `evaluate_rules(swing=)`; `scoring.score_segment` strips ball boxes and omits release in shadow, refuses ball goals in `validate_goal_rule_id`, and reports a goal that cannot be read as `measured: false` (MYS-80).
2. Routers: `/v1/analyze` reads `swing`; the goal chunk endpoint reads `swing` and strips ball boxes from the phase frame it returns.
3. Fixtures: keypoints and detections for the open-side corpus shadow-swing clip (`tests/fixtures/shadow_swing*`), detections for the behind-server one; `shadow_expected_count: 3` for both clips in `tools/segmentation_count_ground_truth.json`.
4. iOS: `SwingKind`; `swingKind` on `ServeSession` and `GoalSession`, `measured` on `GoalAttemptRecord`; the setup picker; `GoalCatalog.goals(for:swing:)`; the coaching, segmentation-free goal chunk and pipeline calls send `swing`; Assessment overlays drop ball boxes; swing wording and the "Shadow swing" label on results, goals and history.
5. Tests: `backend/tests/test_shadow_swing.py`, new cases in `test_goal_session_endpoint.py`, `MyServeCoachTests/ShadowSwingTests.swift` and one pipeline case; each shown failing against its broken guard.
6. Proof: court results unchanged on both labeled corpora; the corpus and home shadow clips through the local backend; the app on the simulator; one Set Goal shadow session on the captain's iPhone at home.
