# MyServeCoach Backend

FastAPI service that receives pose keypoints from the iOS app, runs rule-based serve analysis, and returns coaching cues.

## Run with Docker Compose

```bash
docker compose up
```

The API will be available at `http://localhost:8000`.

## Camera angle

`POST /v1/analyze`, `POST /v1/segment` and `POST /v1/segment/video` take an optional `view`: `open_side` (default) or `behind_server`. Any other value is rejected with 422.

- `POST /v1/analyze` uses `view` to select which rules in `rules.json` apply and to place the trophy pose (from behind it follows crouch depth alone). A `goal_rule_id` must belong to the same view as the request.
- The segment endpoints carry `view` as session context only; serve segmentation is the same for both views today, so it does not yet change their output.
- `POST /v1/goal/session/chunk` takes the same optional `view`. Its `goal_rule_id` must belong to that view: a goal of the other view is rejected with 400.

## Pro comparison

`POST /v1/analyze` takes an optional `pro_id` in its body, and `POST /v1/goal/session/chunk` takes it as a query parameter: the id of a profile in `backend/pros/` (`carlos_alcaraz`, `ben_shelton`). An unknown id, or a pro with no profile for the request's view, is rejected with 400. Only `behind_server` profiles exist so far.

With a pro, the response (and each chunk result) gains `pro_comparison`: `pro_id`, `name` and `checkpoints`, one row per checkpoint the pro's profile includes and the swing can read, passing ones too. A row has `rule_id`, `phase`, `metric`, `measured_value` (torso lengths for distances, degrees for angles), `target` (the pro's median), `match_band`, `close_band`, `grade` (`match`, `close` or `off`), `gap` (measured minus target) and `direction` (`below`, `within` or `above` the match band). Cues, phases and the goal result are unchanged. Without `pro_id` the field is absent. A shadow swing still skips the release and ball checkpoints.

When the pro's profile holds movement curves for the view, `pro_comparison` also has `movement`, read from the body with no ball or racket (so a shadow swing gets the same events):
- `events`: clip seconds for `start` (0.4 s before release), `release` (toss wrist rising past the nose), `trophy_pose` (the front knee's deepest bend), `racket_drop` and `contact` (the hitting wrist's highest point); `null` where the body gave none.
- `stretches`: `start_to_trophy_pose` and `trophy_pose_to_contact`, each with `start_event`, `end_event`, `start_time`, `end_time`, a `features` list and the pro's `skeleton`. A stretch the clip does not cover (for example a clip that starts less than 0.4 s before release) is left out.
- Per feature: `feature`, `unit`, `graded`, `point` (`null` for a whole curve, `"trophy_pose"` for a reading of the start stretch's last point alone), `gap` (RMS of player minus the pro's median curve; a signed time in seconds for `release to trophy pose time`), `spread` (the pro's own spread, never below one pose in time, 1/15 s), `ratio` (gap over spread), `grade` (`match` at 1 or less, `close` up to 2, `off` beyond; `null` for the curves of ankle rise, shoulder tilt and hitting elbow height and for the hitting arm and forearm after trophy pose, which are returned but not graded) and `largest_gap` (`point` of 21, `fraction` through the stretch and the signed `gap` there). A trophy-pose reading (hitting elbow height, body lean over the front foot) is a second entry of the same feature with `point: "trophy_pose"`: `gap` is the signed difference at that one point, `spread` the pro's spread there and `largest_gap` is `null`.
- `skeleton`: per joint, 21 `[x, y]` points of the pro's median motion relative to the mid-hip in torso lengths, as a right-handed server (Shelton is stored mirrored). Skeleton points only.

## Shadow swing

`POST /v1/analyze` takes an optional `swing` in its body, and `POST /v1/goal/session/chunk` takes it as a query parameter: `court` (default) or `shadow`. A shadow swing is a practice swing with no ball. It ignores every ball box, does not report the release phase, and skips every rule on the release phase or one that reads the ball. A `goal_rule_id` for such a rule is rejected with 400 in shadow mode.

A goal result carries `measured`. It is `false` when the goal could not be read on that swing (its phase was not found, or the racket, the ball or a joint was not seen). An unmeasured goal has `passed: false` and a cue saying what was not seen.

## Sample Request

```bash
curl -X POST http://localhost:8000/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "frames": [
      {
        "timestamp": 0.033,
        "keypoints": {
          "right_wrist": { "x": 0.52, "y": 0.31, "confidence": 0.93 },
          "right_elbow": { "x": 0.48, "y": 0.45, "confidence": 0.91 },
          "right_shoulder": { "x": 0.44, "y": 0.55, "confidence": 0.95 }
        }
      }
    ]
  }'
```

Expected response:

```json
{
  "cues": [
    {
      "phase": "trophy_pose",
      "message": "Raise your tossing arm higher at trophy pose — elbow should be at shoulder height.",
      "severity": "major"
    },
    {
      "phase": "contact",
      "message": "Extend fully through contact — you're cutting the swing short slightly.",
      "severity": "minor"
    }
  ]
}
```

## Run Tests Locally

```bash
cd backend
python -m pytest tests/ -v
```

## Local Development

`POSE_MODEL_DEVICE` selects the ONNX Runtime device for pose inference (`cpu` by default).
`DETECTION_MODEL_DEVICE` selects the object detector's device; when unset the detector uses the
host's GPU (`cuda` on NVIDIA, else `mps` on Apple Silicon, else `cpu`). Since P7d (detector input
size 1280) this matters for Set Goal: the fused pipeline at stride 2 (the app's fixed stride) runs
1.11x realtime with both models on `cpu` (below the 1.5x gate) and 2.3x to 2.6x with the detector
on `mps` and pose on `cpu`, which is what the default ships; the `cuda` path is unmeasured
(`phases/2026-12-02-p7d-ball-detection-phase-retune/validation.md`). Docker on a Mac has no GPU
and stays at 1.1x. Do not set `POSE_MODEL_DEVICE=mps`:
rtmlib's bundled YOLOX-m detector fails under CoreML (`Body`'s no-bbox fallback path only).
