# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

MyServeCoach is an iOS application that analyzes tennis serve technique using video capture and AI coaching feedback. The repo holds the SwiftUI iOS app and a FastAPI backend that runs the serve analysis. Phase status and the roadmap are in `specs/roadmap.md`.

## Repository Layout

- `MyServeCoach/MyServeCoach.xcodeproj` — Xcode project; shared scheme `MyServeCoach`
- `MyServeCoach/MyServeCoach/App/` — iOS app source
- `MyServeCoach/MyServeCoachTests/` — iOS unit tests
- `backend/` — FastAPI service: `app/` (routers, engine), `rules.json`, `pros/` (pro profiles: numbers and skeleton points only), `static/reference_frames/`, `tests/`, `tools/`
- `scripts/verify.sh` — pass/fail oracle for the backend and the iOS app
- `specs/` — mission, tech stack, roadmap, off-device pipeline
- `phases/YYYY-MM-DD-<name>/` — per-phase requirements, plan and validation
- `.github/workflows/ci.yml` — pull request checks

## Architecture

**iOS App (SwiftUI + MVVM)** — under `MyServeCoach/MyServeCoach/App/`
- `Views/` — SwiftUI view components (kept thin, no business logic)
- `ViewModels/` — View logic and state
- `Models/SwiftData/` — Persistent data models using SwiftData
- `Services/Video/` — AVFoundation video capture pipeline
- `Services/Pose/` — On-device pose estimation via Apple's Vision framework
- `Services/Coaching/` — Serve analysis logic and coaching cues

**Backend (FastAPI / Python)** — under `backend/`
- REST API receiving keypoint JSON from iOS (`app/routers/`)
- Serve phase detection: trophy pose, racket drop, contact point (`app/engine/phases.py`)
- Angle computation utilities and a rule engine (`app/engine/angles.py`, `app/engine/rules.py`, `rules.json`)
- Returns coaching cues JSON to the iOS app

**Data flow:**
1. User records serve video (AVFoundation)
2. Frames are sampled and pose-estimated on-device (Vision framework)
3. Filtered keypoints are POSTed to the FastAPI backend (URLSession)
4. Backend runs rule-based analysis and returns coaching cues
5. iOS displays keyframe thumbnails and coaching summary (SwiftUI)
6. Results are cached locally (SwiftData)

## Build & Run

**iOS app** requires macOS and Xcode 26.4 or later. Build and run in Xcode:
- Build: `Cmd+B`
- Run on Simulator: `Cmd+R`
- Camera features must be tested on a **real device** (Simulator has no camera)

From the command line, the iOS build and tests run through the same destination as CI:

```bash
xcodebuild build -project MyServeCoach/MyServeCoach.xcodeproj -scheme MyServeCoach \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.4' CODE_SIGNING_ALLOWED=NO
```

**Backend** requires Python 3.12 (matches `backend/Dockerfile`). Python 3.11 or later also works for the local venv:

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Or from the repo root: `docker compose up`. The API is at `http://localhost:8000`.

## Testing

- **Unit tests** — iOS tests use Swift Testing (`import Testing`, `@Test`, `@Suite`); backend tests use pytest. Cover pose pipeline math, video processing abstractions, coaching logic.
- **Manual tests**: serve recording, video playback, pose detection accuracy, edge cases (low light, shaky camera)

Run the checks yourself with the project oracle:

```bash
scripts/verify.sh backend   # pytest against backend/.venv
scripts/verify.sh ios       # xcodebuild test on the iOS 26.4 Simulator
```

Lint runs in CI and locally:

```bash
cd backend && ruff check .                      # bug-class rules only; see backend/ruff.toml
swiftlint lint --config .swiftlint.yml          # errors fail; warnings are reported; see .swiftlint.yml
```

Print Vision results to the console early on for pose debugging.

## Continuous Integration

`.github/workflows/ci.yml` runs on every pull request. A `changes` job reads the pull request's diff and decides which jobs run:
- **iOS** (SwiftLint, then the Xcode unit tests on the Simulator) runs only when the diff touches `MyServeCoach/`, `.swiftlint.yml`, `.github/workflows/` or `scripts/`.
- **Backend** (ruff, then pytest) runs only when the diff touches `backend/`, `.github/workflows/` or `scripts/`.

A job skipped this way reports as passing, so a docs-only pull request runs no macOS job. `workflow_dispatch` runs every job. A pull request is ready to merge when every job that ran passes.

## Walkthrough video

The README plays a short video of the app, refreshed at each release. `scripts/walkthrough.sh` makes it on this Mac: it creates a throwaway iPhone 17 Pro Simulator (iOS 26.4, light mode, 9:41 status bar), starts the backend from `backend/.venv` on port 8000, adds a behind-the-server clip from the git-ignored `backend/tools/calibration_data` to Photos, records the screen while the `MyServeCoachWalkthrough` UI test taps through the app, then edits the recording with Homebrew ffmpeg (captions, the analysis wait cut to about 2 s, under 10 MB). Run it with `scripts/walkthrough.sh --pr <number>` to attach the result to a pull request, which needs gh 2.99 or later.

- The `MyServeCoachWalkthrough` scheme is not run by CI or `scripts/verify.sh`. It needs the backend and a clip in Photos, so run it only through the script.
- `BackendConfig.swift` must hold this Mac's address; the script checks it and stops if it does not match.
- Clips never enter git. Only the behind-the-server clips are used for the public video, because the open-side ones show a face.
- The Simulator cannot film Record New, Set Goal live coaching or Lite analysis (Apple's body-pose request fails there); the closing caption says they are iPhone only.
- If the test's taps break after a UI change, fix them in `MyServeCoachWalkthrough/WalkthroughUITests.swift`. The script reads its `WALKTHROUGH-STEP` lines to place captions.
- The release skill runs this at each release when app code changed.

## Loop-based Development

Features are built using a four-skill loop:

1. **`/spec`** — find the next `⬜ Pending` phase on `specs/roadmap.md`, create a `feature/` branch, and generate the phase triad (`phases/YYYY-MM-DD-<name>/{requirements,plan,validation}.md`) via guided questions before writing any file.
2. **`/phase`** — implement the triad task-group by task-group, self-verifying after each group via `scripts/verify.sh <surface>`, iterating on failures (3-retry budget), then stopping with a task-group summary.
3. **`/phase-review`** — run the three-agent deep review (correctness / design / spec compliance) against the branch diff and the triad, then stop for human review with the synthesized findings. Separate from `/phase` so a review can be re-run after fixes without re-running the implementation loop.
4. **`/merge`** — mark the phase `✅ Complete` in the roadmap, commit, open a PR into `develop`, squash-merge, and delete the branch.

After `/merge`, `develop` is clean and ready for the next `/spec`.

**Verify oracle:** `scripts/verify.sh backend` (pytest) or `scripts/verify.sh ios` (xcodebuild on iPhone 17 Pro / iOS 26.4 Simulator). Camera-dependent code must be validated on a real device separately.

**Also available:** `/release` to cut a versioned release from `develop` → `main`.

## Git & Branch Strategy

- `main` — production-ready releases
- `develop` — active development (branch from here)
- `feature/<name>`, `bugfix/<name>`, `chore/<name>` — short-lived branches

PRs merge into `develop` via squash & merge. Stable releases are tagged (`v0.x.x`) on `main`.

## Planning & Issue Tracking

Work is tracked as issues in the Linear MYS team (https://linear.app/myservecoach/team/MYS/all). Planned work lives in `specs/roadmap.md` as numbered phases; each phase's decisions, deferrals, and known limitations are recorded in its `phases/<name>/validation.md` run notes. Anything worth not forgetting belongs in one of those two places.
