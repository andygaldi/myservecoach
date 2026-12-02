# Phase P7b — Plan

1. Step zero tool and evidence: `backend/tools/left_right_check.py`; real-keypoint fixtures in `backend/tests/fixtures/behind_server/`.
2. Backend context: `backend/app/engine/context.py`; `view` on request models and routers; `score_segment(context=)`.
3. Behind-server rules and count ground truth.
4. iOS: `RecordingAngle`, `ServeSession.recordingAngle`, picker, request plumbing, results and history display.
5. Tests: `backend/tests/test_behind_server.py`, plus the iOS suites touched.
