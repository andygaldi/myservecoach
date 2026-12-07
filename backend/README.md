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
