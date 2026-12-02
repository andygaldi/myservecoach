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
- `POST /v1/goal/session/chunk` has no `view` parameter yet: it accepts open-side goals only and rejects a behind-server `goal_rule_id` with 400.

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

`POSE_MODEL_DEVICE` / `DETECTION_MODEL_DEVICE` select the ONNX Runtime device for pose/object
detection inference (`cpu` by default). On Apple Silicon, `DETECTION_MODEL_DEVICE=mps` is an
speedup for the object detector, and since P7d (detector input size 1280) it is the setting
that keeps Set Goal live: the fused pipeline at stride 2 runs 1.10x realtime on `cpu` (below the
1.5x gate; 2.28x before P7d) and 2.94x on `mps` (stride 4 clears the gate on either, at 2.22x on
`cpu`; `phases/2026-12-02-p7d-ball-detection-phase-retune/validation.md`). Do not set `POSE_MODEL_DEVICE=mps`:
rtmlib's bundled YOLOX-m detector fails under CoreML (`Body`'s no-bbox fallback path only).
