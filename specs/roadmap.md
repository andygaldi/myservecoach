# Roadmap

Phases are intentionally small and independently testable. Each phase should produce working, committable code before moving to the next.

Legend: ✅ Complete · 🔄 In Progress · ⬜ Pending

---

## Lite Mode (Mode 1 — Permanent)

### Phase 0 — Project Foundation ✅

Basic SwiftUI project scaffold with folder structure matching the CLAUDE.md architecture.

### Phase 1 — Video Capture UI ✅

Camera view (full-screen portrait), record/stop button, post-recording preview playback. AVFoundation `AVCaptureSession` pipeline writing to a temp file. Real-device only; Simulator shows a placeholder.

### Phase 2 — On-Device Pose Estimation & Serve Segmentation ✅

Sample frames from the recorded video at a fixed interval. Run `VNDetectHumanBodyPoseRequest` on each frame. Detect serve boundaries by analyzing keypoint velocity across the frame sequence. Output is a list of per-serve keypoint arrays, not a flat stream. Log segmented keypoint JSON to the console. No backend call yet.

### Phase 3 — Backend Scaffold ✅

FastAPI project at `backend/` in the same repo as the iOS app. Implements a `POST /analyze` endpoint that accepts a single serve's keypoint JSON and returns a hardcoded list of coaching cues. This single-serve contract is shared by both workflows — Assessment loops one call per segmented serve; Set Goal calls it once per detected serve. Confirms the iOS ↔ backend contract before any real logic is written.

### Phase 4 — Coaching Rule Engine ✅

Implement `rules.json` threshold config and angle computation utilities. Serve phase detection (trophy pose, racket drop, contact point — corresponding to Stages 3, 4, and 6 of the Kovacs 8-stage serve model; see Pro Version Phase P4 for the complete six-frame model). Unit-tested with pytest. Backend now returns real cues instead of hardcoded ones.

### Phase 5 — Video Library Import ✅

Video input selection screen presented at the start of a session. The user chooses between recording a new clip live or picking an existing video from their Photos library. Selecting a library video feeds it through the same Phase 2 pipeline (frame sampling → pose estimation → serve segmentation) and into the normal flow — results and persistence are identical regardless of input source. Uses SwiftUI's `PhotosPicker` (iOS 16+) to request only the video asset, avoiding a full Photos library permission prompt.

### Phase 6 — Segmentation Calibration ✅

Validate and tune the heuristic phase detection logic against real serve footage. Input videos come from two sources: clips recorded directly with the iOS app and external serve videos imported via the Phase 5 Photos library picker — both go through the same on-device Vision pose estimation pipeline. Export the keypoint JSON from the Xcode console and the video file from the device (AirDrop or Files app). A Python script in `backend/tools/` takes those two files, extracts frame images using OpenCV at the timestamps in the keypoint JSON, and produces an HTML report showing thumbnails of every sampled frame alongside highlighted images of the frame identified for each phase (trophy pose, racket drop, contact). No pose estimation happens in the Python tool — it only handles frame extraction and layout. Compare the report against the source video and adjust `phases.py` heuristics until all three phases land on the visually correct frames across a representative set of serves.

> **Outcome / pivot note**: Phase 6 established that on-device Vision pose estimation is not reliable enough for fully automated segmentation across real-world conditions (varied backgrounds, lighting, court lines). Automatic serve detection also cannot reliably identify racket position, which is critical for accurate phase classification. As a result, Phases 7+ pivot to a **Lite mode**: the app still uses Vision for an initial phase-frame guess, but the user manually reviews and corrects the detected frames before comparison. This is not a stopgap — Lite mode is **Mode 1 of three permanent, user-selectable modes** (see `specs/mission.md` "Capture Modes"). Automated coaching cues (Assessment, Set Goal workflows) are added by Pro 2D and Pro 3D mode (Modes 2 and 3) alongside Lite, not in place of it.

### Phase 7 — Manual Frame Selection UI ✅

After pose estimation runs and produces guessed phase frames (trophy pose, racket drop, contact point), present a "phase review" screen where the user can inspect each guessed frame and scrub through the video to select the correct frame if the guess is wrong. The three phases are shown in sequence; the user confirms each one. The confirmed frames are the canonical phase frames for the session — all downstream comparison and persistence use these frames, not the raw Vision output.

### Phase 8 — Reference Frame Backend & iOS Networking ✅

Pivot the FastAPI backend from a coaching rule engine to a reference frame API. The backend hosts a curated library of phase frames from high-quality serves (trophy pose, racket drop, contact point), organized by phase key. Implement a `GET /reference-frames` endpoint that returns the reference frame library (URLs or base64-encoded images). iOS fetches reference frames via URLSession `async/await` at the end of the phase review step. Network required; show a clear error if the fetch fails.

### Phase 9 — Side-by-Side Comparison Screen ✅

Dedicated SwiftUI results screen showing the user's confirmed phase frames alongside the fetched reference frames. One row per phase (trophy pose, racket drop, contact point): user's frame on the left, reference frame on the right, phase label above. The layout should make it immediately obvious which part of the motion each pair represents. Displayed immediately after the reference frames are fetched.

### Phase 10 — SwiftData Persistence ✅

SwiftData models: `ServeSession` (clip metadata — date, source, input type) with child `ServePhase` records (one per confirmed phase frame, each holding the frame timestamp, the phase key, and the URL/identifier of the reference frame shown). History list screen shows past sessions; tap to re-open the comparison view.

### Phase 11 — Lite MVP Polish ✅

Loading/progress states during pose estimation and reference frame fetch. Error handling (network failure, no pose detected, all phases unconfirmed). Empty states for history screen. Basic app icon and launch screen. **Lite mode (Mode 1) complete — permanent, not superseded by Pro modes.**

---

## Pro Modes (Deferred) — Mode 2 (Pro 2D) and Mode 3 (Pro 3D)

These phases build **two additional, permanent, user-selectable modes** alongside Lite (Mode 1): **Pro 2D mode** (iPhone only, 2D pose) and **Pro 3D mode** (stereo rig, 3D pose), chosen at session setup alongside Lite. Pro 2D ships first — end-to-end from foundation through coaching — before any stereo hardware is introduced. Pro 3D then adds a parallel precision mode. All three modes remain available in the final product; neither Pro mode replaces Lite, and Pro 3D does not replace Pro 2D. All Pro phases are developed Mac-hosted (the Mac is already the Lite backend; no new hardware needed to start) and are **additive** — they introduce new, mode-gated code paths and must not modify Lite-mode files (`PhaseReviewView`, the Lite pipeline/segmentation services, `ContentView`). The final phase (P17) ports the proven Pro pipeline to a Jetson Orin Nano for untethered on-court portability. P17 is explicitly deferrable; all preceding phases run identically on the Mac. See `specs/offdevice-pipeline.md` for the full architecture.

**Off-Device 2D Foundation (P1–P4)** — replaces on-device Vision with a robust pose and object-detection pipeline, validated against real footage before segmentation logic is built on top of it. No new hardware needed.

### Pre-Pro Cleanup ✅

Before starting Pro phases, fix the following items surfaced during loop-based tooling adoption:

- **Stale iOS tests in `MyServeCoachTests.swift`** — three tests reference `Serve` and `RecordServeViewModel` types that no longer exist. These cause `scripts/verify.sh ios` to report build failures unrelated to actual code changes. Delete or rewrite them against the current model.

### Phase P1 — Off-Device 2D Pose Service (Mac dev host) ✅

Mac backend gets a real 2D pose model (RTMPose via ONNX Runtime) behind a new `POST /v1/pose` endpoint, returning per-frame keypoints — the future keypoint source for Pro 2D/3D mode. Build the Vision-joint-name → backend-joint-name translation layer: iOS `PoseFrame.joints` uses Vision raw key names (`right_wrist_joint`, etc.); the backend `Frame.keypoints` schema expects `right_wrist`, `left_shoulder`, etc. Implement the currently-stubbed `App/Services/Coaching/CoachingService.swift` `LiveCoachingService.analyze()` — a `// TODO` pointing at a non-existent endpoint with a mismatched result type — and reconcile `CoachingResult` with the backend `AnalyzeResponse` in `models.py`. **Service-layer only this phase**: `LiveCoachingService` has no in-app caller yet, and `/v1/pose` has no iOS capture-path caller yet — both stay dormant, unit-tested services. In-app wiring lands on a Pro-mode screen in P6, never on the Lite `PhaseReviewView`.

### Phase P2 — Racket & Ball Object Detection ✅

YOLO-class object detector on the Mac for the racket (and ball). Vision never supported racket detection; this is net-new capability. Returns bounding-box positions per frame alongside keypoints, giving the segmentation and phase-detection engines the racket-position signal they need.

### Phase P3 — CV Model Performance Baseline (2D) ✅

Establish a reusable, quantitative performance baseline for P1's pose model and P2's object detector against real tennis serve footage, before P4 combines their signals into segmentation logic — so a bad segmentation result can be diagnosed as "the CV is inaccurate" vs. "the segmentation heuristic is wrong" instead of conflating the two. New tool `backend/tools/pose_benchmark.py`, reusing `calibration_report.py`'s frame-extraction and HTML-report-generation helpers, run directly against the existing `backend/tools/calibration_data/*.mov` videos (real footage from Phase 6; gitignored, local-only — no new recording needed). Computes per-video/per-frame detection rate (person/racket/ball detected?), average keypoint/detection confidence, and inference FPS; produces a visual HTML overlay report for human spot-check (gitignored output alongside the source footage) plus a small, git-tracked numeric summary (aggregate stats only, no images or video) that becomes the reference point for evaluating candidate model or approach swaps later. No ground truth required — matches Phase 6's precedent of visual comparison rather than labeled accuracy metrics; rigorous hand-labeled PCK/mAP accuracy is deferred to Phase P18. Default `pytest` suite uses synthetic fixtures (mirroring `test_calibration_report.py`); the real run against real footage is a manual, opt-in step whose output becomes the committed baseline.

### Phase P4 — Robust Automatic Multi-Stage Serve Segmentation ✅

Combine off-device pose + racket-position signals + background handling (lighting and court-line robustness) to achieve reliable automatic segmentation detecting the six Kovacs key frames directly — the core capability Phase 6 concluded on-device Vision could not provide. In Pro 2D/3D mode, this automatic segmentation replaces the manual-correction step (Phase 7 UI becomes optional QA in Pro modes rather than required). **Lite mode keeps mandatory manual frame correction permanently — this phase does not touch the Lite `PhaseReviewView` or its flow; it only affects the Pro 2D/3D pipeline.** Re-validate using the `backend/tools/calibration_report.py` HTML-report workflow against the same serve footage used in Phase 6. Extends `backend/app/engine/phases.py` from 3 to 6 detected frames.

The six detected frames map to the following stages of the Kovacs & Ellenbecker (2011) biomechanical model — *A Biomechanical Review of the Tennis Serve* ([PMC3445225](https://pmc.ncbi.nlm.nih.gov/articles/PMC3445225/)):

| Stage | Name | Description | Kovacs angles / criteria | Legacy key |
|---|---|---|---|---|
| 1 | Start | Stance and initial alignment | Minimal muscle activation; ground force generation begins | *(new)* |
| 2 | Release | Ball toss | Toss slightly lateral to overhead; ~100° arm abduction target | *(new)* |
| 3 | Loading | Weight transfer and coil | Front knee flexion >15°; shoulder/pelvis lateral rear tilt; vertical GRF 1.68–2.12× body weight | `trophy_pose` |
| 4 | Cocking | Trophy pose → max external rotation | Shoulder abduction 101° ± 13°; ext. rotation 172° ± 12°; elbow flexion 104° ± 12° | `racket_drop` |
| 5 | Acceleration | External rotation → contact | Peak leg EMG; lead knee extension velocity 800° ± 400°/s; trunk rotation reversal | *(dynamic phase — not a discrete frame)* |
| 6 | Contact | Ball strike | Trunk tilt 48° ± 7°; shoulder abduction ~100–110°; elbow flexion 20° ± 4° | `contact` |
| 7 | Deceleration | Arm and trunk deceleration | Eccentric shoulder distraction 0.5–0.75× body weight; up to 300 N·m trunk-arm deceleration torque | *(dynamic phase — not a discrete frame)* |
| 8 | Finish | Front-foot landing | Horizontal braking forces; eccentric lower-body loading | *(new)* |

Stages 5 (Acceleration) and 7 (Deceleration) are continuous motion phases between key frames, not single poses — they are not detected as discrete frames. Lite mode captures stages 3, 4, and 6 only (trophy pose, racket drop, contact point) and continues to do so permanently. This phase adds Start, Release, and Finish for Pro 2D/3D mode, completing the six-frame model there. Frame detection runs on 2D pose + racket signals and works for both Pro 2D and Pro 3D mode.

**Pro 2D mode coaching (P5–P7e)** — the first fully usable Pro experience; iPhone-only, no stereo hardware needed. The coaching engine built in Lite Phases 3–4 is dormant in Lite mode; these phases activate it for Pro 2D mode. **A mode-selection step (Lite / Pro 2D / Pro 3D) at session setup gates which pipeline runs; Pro coaching screens introduced by P6+ are separate from the Lite `PhaseReviewView`/comparison flow and do not modify it.**

### Phase P4b — Segmentation Heuristic Refinement ✅

Iterate on P4's six-frame segmentation and phase-detection heuristics against more real
footage, before P5 calibrates rule thresholds against them. Re-tunes the tunable constants
(`MIN_REST_SECONDS`, `LOW_MOTION_VELOCITY_THRESHOLD`, `RACKET_DROP_ELBOW_WEIGHT`,
`RACKET_DROP_RACKET_WEIGHT`) against additional calibration videos, and revisits any of the
`start`/`trophy_pose`/`contact`/`racket_drop`/`finish` heuristics found to be unreliable — for
example, `trophy_pose`/`racket_drop` landing less cleanly on some real footage, or `racket_drop`
failing when `trophy_pose`/`contact` resolve to adjacent sampled frames because the whole
Cocking→Contact motion fell within a single sample step (a denser default `--stride` and a more
robust `contact` signal — e.g. racket/ball proximity, not just peak wrist height — are both
candidates). Extends `backend/app/engine/phases.py` and `backend/tools/segmentation_report.py`;
does not change the
six-frame model's shape, the `ServePhase` enum, or anything outside the Pro 2D/3D pipeline.

### Phase P5 — Rule Calibration (2D) ✅

Ground the `rules.json` thresholds in real 2D-measured joint angles now that reliable phase frames are available from P4. Run `backend/tools/analyze_angles.py` against the validated P4 phase frames and compare measured 2D joint angles against the current thresholds; update, add, remove, or re-weight rules accordingly. Note the 2D-projection caveat — foreshortening from a single camera systematically underestimates angles like shoulder external rotation; these thresholds serve Pro 2D mode and are re-derived on 3D angles for Pro 3D mode in Phase P10.

### Phase P6 — Automated Coaching Cues / Assessment (2D) ✅

**Builds the mode-selector, first appearance (2-way).** This is the first phase with any Pro-facing screen, so it also owns building the session-setup mode-selection step that gates entry to it: a **Lite / Pro 2D** choice shown at session start (natural insertion point: at or just before `VideoSourceSelectionView`, today's session entry). Selecting **Lite** routes into the existing, byte-for-byte-unchanged Lite flow (`VideoSourceSelectionView` → pipeline → `PhaseReviewView` → comparison) — the selector must not modify `PhaseReviewView`, the Lite pipeline/segmentation services, or the internals of `VideoSourceSelectionView`'s Lite path; if a wrapper/parent view is introduced at session entry, Lite's downstream views are navigated to unchanged. Selecting **Pro 2D** routes into the new Pro pipeline described below. (Pro 3D is not an option yet — added in P8.) The exact UI form and default/persistence behavior (segmented control vs. first-run screen, remembered-per-user vs. per-session) are decided during this phase's `/spec`.

For each auto-detected phase frame, POST keypoints to `POST /v1/analyze`; receive and display the `AnalyzeResponse` cue list on a **new, Pro-mode-gated coaching-results screen** — distinct from the Lite comparison screen, reachable only when Pro 2D mode is selected via the selector built above. Wires `LiveCoachingService.analyze()` (built service-layer-only in P1) into the app for the first time. Add SwiftData fields to persist cues alongside the phase frames already stored. Requires P4 (automatic segmentation) and P5 (calibrated 2D rules).

> **Known gap (TODO, future phase):** `segment_serves` (`backend/app/engine/phases.py`) always returns
> at least one segment for any non-empty frame list — even a clip with no genuine serve motion
> falls through to a single whole-clip segment rather than an empty list. This makes the P6 iOS
> pipeline's `ProServeAnalysisError.noSegmentsDetected` path (and its "No serves detected in this
> clip" messaging) real and tested, but currently unreachable from the actual backend — a
> serve-free clip will instead produce one low-quality "Serve 1" section with unreliable cues
> instead of a clean error. Fixing this means teaching `segment_serves` (or a caller) to recognize
> a segment with no real motion and drop it, which is a heuristic change out of scope for P6 —
> revisit alongside P7 (which also depends on `segment_serves` for continuous multi-serve capture
> and would benefit from the same fix) or as a small standalone heuristic phase.
>
> → **Now scheduled as Phase P6b.**

> **Known gap (TODO, future phase):** P6's original iOS-side per-frame JPEG-upload architecture
> (sample frames via `AVAssetImageGenerator`, encode via `UIImage.jpegData`, upload individually to
> `/v1/pose`/`/v1/detect`) was replaced mid-phase with server-side video-file upload
> (`POST /v1/segment/video`) after real-device testing found the on-device extraction/encoding
> pipeline wasn't pixel-equivalent enough to the OpenCV-based extraction `segment_serves` was tuned
> against — a real 3-serve clip was silently under-segmented to 1 detected serve. The pivot also
> locks Pro 2D live recording to 720×1280@30fps (`CameraService.swift`, mode-gated — Lite's `.high`
> preset is unchanged), matching the resolution/frame rate `segment_serves` was validated against;
> testing across 5 real clips found all three 60fps/4K clips under-segmented identically while
> 30fps clips did not have that failure mode. Two residual gaps remain, confirmed but not fixed
> during this pass (fixed threshold, percentile-adaptive threshold, peak-detection, and
> `MIN_REST_SECONDS` tuning were all tried and rejected — see
> `phases/2026-07-10-p6-automated-coaching-cues-assessment-2d/requirements.md` for the full
> investigation): (1) even at the locked 720×1280@30fps, a player with an elaborate pre-serve
> routine (multiple ball bounces, grip adjustments) can still false-split a single serve into two
> — confirmed via a real clip that over-segmented 2 genuine serves into 3; fixing this needs
> proper P4b-style calibration with a larger hand-labeled dataset covering varied player routines,
> not a quick constant tweak. (2) The 720×1280@30fps lock only applies to *live-recorded* Pro 2D
> clips — Photos-library imports are copied as-is (`LibraryVideoExporter.copyToTemp`, not
> re-encoded) and can still arrive at other resolutions/frame rates, carrying the same
> under-segmentation risk the lock was meant to close.
>
> → Residual gaps (1) and (2) **now scheduled as Phase P6b.**

### Phase P6b — Segmentation Robustness & Empty-Clip Detection (2D) ✅

Closes all three `segment_serves` known gaps left open by P6, scheduled ahead of P7 because P7's
continuous multi-serve capture inherits every fix. **Empty-clip detection:** teach `segment_serves`
(or its caller in `backend/app/engine/phases.py`) to recognize a segment with no genuine serve
motion and drop it, so a serve-free clip returns an empty segment list — making the
already-built-and-tested `ProServeAnalysisError.noSegmentsDetected` / "No serves detected in this
clip" path reachable end-to-end from the real backend. **False-split reduction:** P4b-style
calibration against an expanded hand-labeled dataset
(`backend/tools/segmentation_ground_truth.json`) covering varied pre-serve routines (multiple ball
bounces, grip adjustments), so an elaborate routine no longer over-segments one serve into two.
**Import normalization:** normalize Photos-library imports to the validated 720×1280@30fps before
segmentation (re-encode in `LibraryVideoExporter.copyToTemp` or a dedicated export path), mirroring
the live-recording lock already in `CameraService.swift` and closing the import path's
under-segmentation risk. Requires P4/P4b and P6.

### Phase P6c — Assessment Results Visualization (2D) ✅

Turns the plain per-serve cue list into an aggregate, visual assessment. **Backend:** extend
`AnalyzeResponse`/`Cue` (`backend/app/models.py`, `engine/rules.py`, `engine/phases.py`) to surface,
per detected phase, the frame index/timestamp, and per cue the measured metric value plus ideal
target/threshold (the deviation) — `detect_phases` and `evaluate_rules`/`_passes` already compute
both and currently discard them. **iOS — retain frames & keypoints:** carry the flagged-phase
frame's keypoints (`BackendFrame.keypoints`) and extract its image from the recorded/imported video
at the returned timestamp (reuse `FrameThumbnailGenerator`) into
`AssessmentServeResult`/`AssessmentServeDisplay`, persisted alongside cues via a new SwiftData field
mirroring Lite's `PhaseRecord.frameImageData`. **iOS — aggregate cue view:** group cues by `ruleId`
across all serves ("across X serves, 'Keep your tossing arm more vertical' was flagged N times")
instead of only per-serve bullets, in `AssessmentResultView.swift` /
`AssessmentResultViewModel.swift`. **iOS — skeleton overlay + deviation (pulled forward from P13):**
net-new `Canvas`/`Path` renderer drawing the pose skeleton on the phase frame plus a visual
indicator of the deviation from the rule's ideal alignment (e.g. measured toss-arm segment vs. the
ideal vertical for `trophy_toss_arm_vertical`); no overlay renderer exists in iOS today. This
delivers P13's "skeleton on results-screen keyframes" ahead of schedule — P13 is narrowed
accordingly (see below). Requires P6; benefits from P6b's cleaner segmentation.

### Phase P6d — Serve Count Robustness ✅

Replaces gap-detection with event-counting as the source of the serve count. Scheduled ahead of P7 because P7's continuous multi-serve capture depends on the count being right more directly than anything else on the roadmap, and ahead of P7b so a second camera view isn't calibrated on top of a miscount.

**The defect.** `segment_serves` infers the count from *absences* — sustained low-velocity gaps between serves. `_frame_velocity` divides displacement by `dt`, and `dt` is exactly `stride/fps` (fixed `DEFAULT_STRIDE = 2`, timestamps synthesized as `idx/fps` in `video_sampler.py`). The motion signal is genuinely fps-invariant; the keypoint *noise* is not. Measured on `ag_three_serves.MOV` — the 30fps clip every constant was calibrated against — by inferring pose once and subsampling so only `dt` varies:

| stride | dt | segments detected (true: 3) | p10 velocity |
|---|---|---|---|
| 1 | 0.033s | **1** | 0.0501 |
| 2 | 0.067s | 3 ✓ | 0.0422 |
| 3 | 0.100s | 4 | 0.0400 |
| 4 | 0.133s | 3 ✓ | 0.0368 |
| 6 | 0.200s | 4 | 0.0383 |

Noise scales as roughly `dt^-0.22` (temporally correlated, not white), so 60fps costs only ~1.2× — but the margin was never there: the 10th-percentile velocity exceeds `LOW_MOTION_VELOCITY_THRESHOLD = 0.03` at *every* stride, so rest detection survives on the bottom decile of the distribution. Counts are non-monotonic in `dt`, meaning stride 2 landing on the right answer is closer to coincidence than calibration. This is the root cause behind P6's finding that 60fps/4K clips return 1 serve regardless of true count — which P6 addressed by constraining the input (720×1280@30fps capture lock, import re-encode) rather than fixing the algorithm.

**Why it survived P4/P4b/P6/P6b.** The ground-truth corpus cannot observe it. `ag_three_serves.MOV` is the only multi-serve clip and it is 30fps; all five ~57–60fps clips are single-serve, where under-segmentation is invisible. `test_segmentation_is_fps_invariant` passes because its fixture emits an identical `x` every frame — rest velocity is exactly 0.0, so noise-driven failure is unobservable by construction.

**The approach.** Count a positive event instead: hitting-wrist height peaks, one per serve, via a body-relative floor (`neck + k·|neck − pelvis|`) plus greedy non-max suppression with a minimum temporal separation. Pose is the reliable signal — 100% person detection, 0.775 mean keypoint confidence — whereas ball detection is present in only **10.8%** of frames and is documented to vanish *at the contact instant* to motion blur, so a ball-based contact counter would depend on the weakest signal in the system exactly when it fails. Peak count becomes authoritative; velocity is demoted to *placing* boundaries rather than deciding how many there are. The hitting-side restriction is load-bearing — it is what rejects an aborted toss-and-catch, where the toss arm rises but the hitting arm does not.

**Corpus first.** New footage is a blocking prerequisite: an fps matrix (2/3/5 serves at both 60fps and 30fps), a held-out clip reserved from all tuning, and negative cases — toss-and-catch, elaborate ball-bounce routine, idle-only, shadow swing. Serve counts are the headline metric and need no timestamps. `segmentation_report.py` gains a `--score` mode (it computes no metrics today) and a keypoint-caching sweep tool makes parameter search instant rather than minutes of CPU per question.

**Escalates the handedness seam.** `HANDEDNESS` (`phases.py:13`) hardcodes a right-handed server. Today a wrong hitting side produces wrong cues; once the count derives from the hitting wrist it produces the wrong *serve count* — so P7b's handedness note is promoted from known limitation to prerequisite. Requires P6b. **Lite mode is untouched** — `segment_serves` is Pro-path only.

### Phase P7 — Goal Library & Set Goal Session Mode (2D) ✅

Continuous recording session with automatic per-serve detection (P4) and per-serve analysis. Define a goal catalog; backend returns `goal_result: { passed: bool, spoken_cue: String }` alongside normal cues. Deliver audible pass/fail feedback via `AVSpeechSynthesizer` so the player can stay focused on the court between serves. Mac-hosted; becomes field-portable after the P17 Jetson migration.

### Phase P7a — Set Goal UX Follow-Ons (2D) ✅

Small, independent fixes and enhancements surfaced during P7's manual real-device testing
(`phases/2026-08-28-p7-goal-library-set-goal-2d/validation.md` Run Notes), scheduled ahead of
P7b so the second camera angle isn't calibrated on top of a still-rough Set Goal UX.

- **Front camera for Set Goal.** Recording is currently locked to the rear camera; add front-camera
  selection to the Set Goal recording flow.
- **Cancel/discard from the results screen.** No way to abandon a Set Goal session without saving —
  add a Cancel action that returns to mode selection without persisting.
- **Lite mode hides the Assessment/Set Goal toggle.** The toggle is Pro-2D-only but currently
  remains visible after switching to Lite; should disappear.
- **Toggle-visibility state bug.** Lite → Record New → back arrow leaves the Assessment/Set Goal
  toggle hidden even after switching back to Pro 2D, until a Pro 2D → Record New → back-arrow cycle
  restores it. Root-cause and fix the underlying state, not just the symptom.
- **Skeleton overlay on Set Goal results.** Show a still frame with pose skeleton overlaid per serve
  on the results page, matching the Assessment history page's treatment.
- **More specific spoken cues on goal miss.** Replace generic phrasing ("elbow not in line with
  shoulders at trophy pose") with more actionable cues (e.g. "elbow too low").

Requires P7. Lite mode is untouched except for the toggle-visibility fixes above, which only
affect the Pro-2D/Lite mode-selector shell, not Lite's pipeline or views.


### Phase P7c — True-Degree Angle Numbers (2D) ✅

Reports the angle metrics in true degrees. Keypoints are normalized x by width and y by height, which squashed every image into a unit square: at the locked 720×1280 capture a limb truly 30° off vertical read ≈45.8°, and the `°` shown in the results caption was not an anatomical angle. Frames now carry `aspect_ratio` (width / height); the `angle` and `angle_from_vertical` rule metrics scale x by it before measuring, the iOS overlay draws its ideal rays and arcs in the same true-proportion space, and the five angle rules were recalibrated on the five reference serves. Phase detection moved to the same space; on the seven calibration clips that adds one failure to the three already known (vesa_slow_mo trophy pose, 0.38 s off), accepted by the captain and left for later retuning. Results saved before this phase keep their old numbers and thresholds, and their overlay still draws in the squashed space.

### Phase P7b — Behind-Server Camera Angle (2D) ✅

Pulled forward from P15 and scheduled ahead of P8: proving a *second single-camera angle* end-to-end is a smaller, cheaper test of the "does the pipeline generalize beyond the one view it was calibrated on" question than building a stereo rig, and everything learned here — the view-tagged rule set, the angle-selection step, per-view segmentation calibration — is a prerequisite the P8/P9 3D path would otherwise have to invent under harder conditions.

**Step zero — confirm the pose model can tell left from right.** Every rule and every phase detector keys off anatomical joint names (`right_wrist`, `left_shoulder`). Those names are anatomical rather than image-relative, so they *should* be view-invariant — but pose models are measurably weaker at left/right disambiguation from behind, where the face and front-of-body cues are gone. A model that swaps sides on some frames makes everything downstream quietly wrong rather than absent, which is far harder to debug than a missing keypoint. Run the existing `/v1/pose` over the behind-server footage and check left/right consistency across frames **before** building anything. If it is unreliable, this is a model problem, not a threshold problem, and the phase's shape changes completely — so this gates the two task groups below rather than running alongside them.

**Segmentation from behind.** `segment_serves` and `detect_phases` were calibrated on open-side motion across P4/P4b/P6b; the dominant horizontal motion cues change substantially from behind, where the toss and racket travel largely *toward* the camera. Note the asymmetry to close: `evaluate_rules` got a `view` parameter, but `detect_phases` (`backend/app/engine/phases.py:240`) takes only `(frames, detections)` and every threshold it uses is a module-level constant. Assume per-view constants are needed rather than treating them as a fallback. The five detectors are not equally exposed — vertical comparisons survive a camera move, depth-axis motion does not:

| Detector | Signal | Behind-server risk |
|---|---|---|
| Release (`phases.py:254`) | `ball_y > toss_wrist_y > toss_shoulder_y` | **Low** — pure vertical comparisons |
| Trophy (`phases.py:292`) | hip height (vertical) + toss-arm elbow angle | Moderate — half the signal is robust |
| Contact (`_find_contact_idx`) | wrist height + racket-ball *image* distance | Moderate — image-close can be depth-far from behind, so more false peaks |
| **Racket drop (`phases.py:336`)** | `forearm_angle_from_vertical` | **Highest** — the forearm's swing "down and behind the body" is exactly the depth axis from this view, so it foreshortens hardest. Already the hardest phase to pin on the open side (P6b set `RACKET_DROP_SMOOTHING_WINDOW = 1` because its window is 1–4 frames on fast swings). |
| Finish (`phases.py:354`) | knee flexion, hip→knee→ankle | Moderate — foreshortened |

Spend calibration effort in that order. Extend `backend/tools/segmentation_ground_truth.json` with hand-labeled behind-server segments and re-run `segmentation_report.py` the way P6b did.

**Angle selection & plumbing.** Add a recording-angle step (open side / behind server) to Pro 2D session setup, alongside the existing mode selector. Angle is a separate axis from mode, so it belongs in its own `RecordingAngle` type and its own persisted field rather than as extra `SessionMode` cases — otherwise P15's closed-side variant turns a two-case enum into six. Thread the chosen view through `POST /v1/analyze` to `evaluate_rules`, which already takes a `view` parameter and already filters `_RULES` by it (`backend/app/engine/rules.py:112,117`) — but nothing calls it with anything other than the default, because `analyze.py` never passes one. The `_Rule.view` field is deliberately a plain `str`, not a `Literal`, so `"behind_server"` needs no model change.

**Behind-server rule set.** Import the existing behind-server footage into `backend/tools/calibration_data/behind_server/` and re-run `analyze_angles.py` to derive thresholds for this view, adding `"view": "behind_server"` rules to `rules.json` alongside the nine open-side rules, which stay untouched. Expect the rule *set* to differ, not just its thresholds: some open-side rules are meaningless or inverted from behind (`racket_drop_ball_front` measures `ball_offset_x`, which reads as depth rather than in-front-of-body from this view), while behind-server exposes biomechanics the open side cannot see — lateral toss placement and shoulder-hip separation being the obvious candidates. Rules that genuinely hold in both views are duplicated per view rather than shared, so each view's thresholds stay independently calibratable.

**Results & overlay reuse.** The P6c overlay renderer, aggregate cue view, and history replay are view-agnostic — they draw whatever joints a cue names — so this phase should add no new results-screen UI beyond surfacing which angle produced the session. If the overlay needs per-view special-casing, that is a signal the cue data model is wrong, not that the renderer needs a branch.

**Handedness seam — check what P6d left.** `HANDEDNESS` (`backend/app/engine/phases.py:13`) is a module-level constant hardcoding a right-handed server. It is orthogonal to view (joint names are anatomical, so they don't flip with the camera), but it is the same *shape* of problem: a per-session fact frozen into a global. P6d escalated this from a cue-quality issue to a count-correctness one and either resolved the seam or explicitly declared left-handed servers unsupported — confirm which before starting. If the seam is still open, this phase threads `view` through every call site that would also carry handedness, so it remains the cheap moment to put both in one per-session context rather than leaving two mechanisms for the same kind of variation.

**Sequencing.** Left/right sanity check → segmentation and phase detection → rules. A failure at the first step invalidates the other two, and thresholds calibrated on top of mis-detected phases are worse than no thresholds at all.

Requires P6c (the cue/overlay surface these rules render through) and P6b (segmentation baseline). Does not require P7 — the goal engine is orthogonal — but is scheduled after it to keep the Pro 2D block contiguous. **Lite mode is untouched and remains open-side only.**

> **Outcome note**: P7b shipped the behind-server angle, but the plan above was wrong in several places.
> - **Per-view constants were not needed.** Every threshold and detector constant is unchanged. One behind-only branch was needed: trophy pose uses crouch depth alone, because from behind the toss arm reads straightest 0.2–0.5 s before trophy pose, and the combined signal fired early.
> - **Detector risk.** The table rated racket drop riskiest and trophy pose moderate. Trophy pose was the one that broke; racket drop was early on the same serves and came right once trophy was fixed.
> - **Labels went into new files**, `backend/tools/behind_server_phase_labels.json` and `backend/tools/segmentation_count_ground_truth.json`, not `segmentation_ground_truth.json`. `segmentation_report.py --score` still does not differ by view.
> - **Left/right check.** A shoulder-position test was rejected: it holds on only 50–88% of frames as the torso turns. Swap detection plus toss-before-hit (`backend/tools/left_right_check.py`) passed all 11 clips.
> - **Rule set.** The lateral toss and shoulder-hip rules were not added. The behind-server set is six rules copied from the open side. Three candidates were dropped: shoulders stacked (reads shoulder width from behind and fires on every serve), ball in front (depth axis), and ball height (ball found on only 8 of 13 serves).
> - **Goal engine.** It is not orthogonal: goal rules belong to a view, and a goal from the other view is refused. Set Goal stays open-side only until P7e.
> - **Handedness** was resolved as one per-session setting (`ServeContext`), right-handed only.
> - **Known limits:** one player, right-handed, flat serves only. No footage of a faulty serve from behind, so the thresholds are shown not too tight, not shown to catch faults.

### Phase P7d — Ball Detection & Phase Retune (2D) ✅

Ball detection is the weak input behind the server. Measured by running the backend's detector over the hand-labeled toss window of each serve (ball release to contact, every second frame), a ball near the player and above the waist is found in 57% of toss frames from behind (18 serves) and 30% on the captain's own open-side clips (7 serves) at today's setting (`yolo11n`, `imgsz` 640). The count is a rough stand-in for the tossed ball, not a hand check.

| Setting | Behind, ball near player | Open-side clips, ball near player | Processor ms per 720×1280 frame |
|---|---|---|---|
| Small model, half size (today) | 57% | 30% | 19 |
| Small model, full size (`imgsz` 1280) | 87% | 73% | 50 |
| Medium model, full size | 98% | 79% | 161 |

On `alcaraz_serve_1`, which misses four phases today, toss frames with a ball go from 1 to 76. At full size two or more ball boxes appear in about a fifth of toss frames, and the engine takes the first one, so the phase code has to choose the right box.

Requires P7b (the behind-server labels and the per-session view). **Careful review:** this changes how every Pro 2D session places its phases.

- Run the detector at the frame's full resolution (`object_detection.py`). Start with the small model; try the medium one only if phase scores need it.
- Pick the ball nearest the toss hand above the shoulder, instead of the first ball box, in both `phases.py` and `rules.py`.
- Commit a new detection baseline with `tools/pose_benchmark.py`.
- Re-score phases on the seven open-side clips and the 18 labeled behind-server serves, and serve counts on both count corpora. No new misses. Report which of the known open-side misses close: `serve_2` trophy; `vesa_slow_mo` trophy and contact; `alcaraz_serve_1` start, release, racket drop and finish.
- Re-try the behind-server ball-height rule that P7b dropped; add it only if it calibrates on the 18 serves.
- Check Set Goal's latency budget with `tools/goal_latency_probe.py` on the processor.
- Out of scope: training a tennis-ball model or a ball-tracking network, unless the full-size setting falls short. Lite is untouched.
- Gate: `scripts/verify.sh backend`, `scripts/verify.sh ios`, the scoring runs above, and one Assessment on a real iPhone from each angle.

> **Outcome note**: P7d shipped the full-size detector, the toss-ball pick and the contact retune. Its findings:
> - **Set Goal needs a GPU.** Its budget is 1.5× the processor-only speed. Detection on the Mac's Apple GPU runs 2.3–2.6× faster; the processor alone, or Docker on a Mac, runs 1.1×. The NVIDIA path is unmeasured.
> - **Set Goal counts hold at full size.** The Set Goal path was replayed on the 18 count clips at detector sizes 640 and 1280, and every count matched at both sizes: 16 of 16 blocking clips right, and the two shadow-swing clips read 3 for 2, a known limit since P6d.
> - **Behind toss height not added.** It reads 0.23 to 0.42 on 17 good serves. The 4-serve clip's serve 3 reads 0.06 because the ball pick finds another ball.
> - **Open-side toss ranges refit** on nine serves.
> - **iPhone check skipped.** The real-iPhone Assessment from each angle was skipped by choice; labeled-clip scoring and simulator tests stood in. The captain chose to ship P7e without its on-court session, so the real-iPhone Assessment from each angle is still open. P7g filmed one normal-serve clip per angle (Dec 12) and the backend scoring of both is recorded (the Assessment cues on those frames are in `phases/2026-12-12-p7g-on-court-session/validation.md`); the captain's own import of each clip into the app's Assessment, at home, is the check still open.

### Phase P7e — Goals for Each Camera Angle (2D) ✅

Set Goal offers only open-side goals today, because goal rules belong to a view and the backend refuses a behind-server goal. This phase gives each recording angle its own goal list and adds the behind-server goals. **Careful review:** this adds behind-server goals and changes the goal list per angle.

Requires P7b; benefits from P7d. The nine open-side goals stay as they are. Lite mode is untouched.

**Goal list per angle.** The goal catalog lists goals per recording angle, and the goal picker shows only the chosen angle's goals. The behind-server goals are:

- **Release:** no goals.
- **Trophy pose:** racket on the hitting side or body. Hitting elbow behind the body, about 90° between elbow and torso.
- **Racket drop:** toss height; toss location (left or right); depth of racket drop (how far down the back the racket gets); thoracic extension.
- **Contact:** shoulder angle at contact (the server should be kind of sideways).

**Toss range.** Set an acceptable range, something like above the eyes to above the hitting shoulder. Set its numbers from the good serves, then check them on deliberate off-line tosses in the on-court session.

**Step zero.** Make the toss-ball pick right on all 18 labeled behind serves, for example by following the ball from release. Then choose the steadiest left/right reading: reference point (toss shoulder, head or body middle) and moment (racket drop or the ball's highest point).

**New rules.** Behind-server toss height and toss left/right at racket drop. Messages and cues say left or right, never in front.

**Trophy pose.** Re-check the three trophy rules copied from the open side (elbow line, toss arm straight, toss arm upright loosened to 40 degrees) from behind. Rename, re-word or drop each.

**Plumbing.** Angle picker for Set Goal; the view on `/v1/goal/session/chunk`; spoken cues in `goal_cues.py`; the angle saved and shown on Set Goal results and history.

**Gate.** `scripts/verify.sh backend` and `scripts/verify.sh ios`; every behind rule passes on the 17 good labeled serves; Set Goal counts from behind through the Set Goal path match the baseline of 8 of 8 blocking behind-server clips right at full size; one on-court iPhone session with Set Goal from behind, plus one Assessment from each angle (the P7d check that was skipped) and the deliberate off-line tosses.

> **Outcome note**: P7e shipped the goal list per angle and the behind-server goals in Set Goal. Its validation record is `phases/2026-12-02-p7e-goals-for-each-camera-angle/validation.md`. Its findings:
> - **Toss left/right range.** The range is the literal nose-to-hitting-shoulder span plus a 0.03 margin. The span is small (median 0.019 of frame width), so the margin sets most of the range. It flags 13 of the 18 good serves, 12 of them on the hitting side. Taking the span from the contact frame instead still flags 12 of 18, so the flags are not a quirk of the moment chosen. The toss rule stays as it is: P7h found the ball in 1 of 20 pro serves, so it could not re-score it from pro footage and only converted it to torso lengths.
> - **Departures from the list above.** The hitting elbow "behind the body" is not measured; "about 90 degrees" is a 35 to 110 degree range in 2D; contact "sideways" is read as the hitting shoulder raised, not body turn.
> - **Filed as later goals.** Racket side at trophy pose (MYS-67). Thoracic extension is replaced by chest facing upwards at racket drop, viewed from behind (MYS-68); P7h measured the plan's reading from behind and it does not separate the pros from the measuring error, so no range was set and the goal stays in the backlog. MYS-103's measuring moves the chest view to the open side: the behind-view torso-shortening retry is dropped, since the player's 0.90-1.05 at racket drop sits inside the pros' 0.52-2.40 and one pose moves the ratio 0.12 (P7n part 3 holds the open-side reading).
> - **On-court check not run.** The real-iPhone checks (Set Goal from behind, the Assessment from each angle and the off-line tosses) are in the on-court session (P7g, MYS-69). The captain accepted shipping P7e without it. P7g's clips (Dec 12) scored the toss range on eight deliberate off-line tosses: the range flags all four tosses too far right and two of the three measurable ones too far left, but it also flags all four normal serves (they read 0.16 to 0.40 past the range's 0.14 edge). Set Goal from behind on court was not run: the clips were filmed with the iPhone Camera app. Detail in `phases/2026-12-12-p7g-on-court-session/validation.md`.

### Phase P7f — Retro Tennis App Design ✅

App-wide design refresh: a retro tennis look with tennis colors, a vintage display font and a few tennis details. Behavior, wording and saved data do not change. Lite files change in look only; this is an explicit exception to the rule that Pro phases leave Lite files alone.

**Look (approved from the Claude Design drafts).**

- **Palette: Grass court**, each color a day and a night-court pair that follows the phone's appearance: background `#F3EDDA` / `#0E2217`, card `#FBF7EA` / `#163222`, text `#1B2A1F` / `#EFE8D2`, secondary text `#5A6656` / `#A3B09F`, court line `#D3C9AB` / `#2B4A37`, main color `#1F5135` / `#DDE25A`, ball yellow `#D4DA3A` / `#DDE25A`, scoreboard numbers `#E4E86A` / `#DDE25A`, major cue `#B23A2A` / `#EE7A66`, minor cue `#B86E0C` / `#E9A93A`, good line `#2E7A48` / `#6CC48A`. Text is 4.9:1 or better, severity dots 3.7:1 or better.
- **Type:** Fraunces (open license, bundled) at heavy weight with its soft setting for titles, scoreboard numbers and main buttons. Body text stays the system font.
- **Details:** double court-line card borders, a three-stripe divider under titles, a tennis-ball emblem, a scoreboard panel for counts, a themed tab bar.
- **Icon:** idea A, a ball over cream and yellow stripes on court green.

**Build, three pull requests into `develop`.**

1. **Theme and home screen** (this phase's first piece): the `Theme` tokens, bundled font, shared card, stripe and emblem pieces, the Home screen restyle, and this text. The captain checks Home on an iPhone.
2. **The other screens:** every remaining drawn view and the overlay colors, using the shared pieces. The captain checks every screen.
3. **App icon and launch screen.**

**Gate.** `scripts/verify.sh ios`; Home checked in day and night on the simulator, then by the captain on an iPhone after piece 1; every screen and the icon after pieces 2 and 3.

> **Outcome note.** All three pieces merged: the theme and Home screen (PR #42), the other screens (PR #44), and the app icon and launch screen (PR #43). Phase folder: `phases/2026-12-03-p7f-retro-tennis-design/`. No iPhone check of the camera screens or the icon is recorded. P7g's Dec 12 session filmed with the iPhone Camera app and did not use the app, so the check is still open.

### Phase P7g — On-Court Session (2D) 🔄

One on-court iPhone session, filmed by the captain only, with the captain as the only player (one player stays a known limit). It runs the real-iPhone checks that P7d and P7e skipped:

- An Assessment from the open side, and one from behind (P7d's check).
- Set Goal from behind with the toss left/right goal (P7e's check).
- 6 deliberate off-line tosses, to check the P7e toss range.
- 3 trophy poses with the racket off the hitting side, the deliberate-fault footage MYS-67 needs.
- The P7f camera screens and the app icon, on the iPhone (P7f's check).
- 3 serves from the open side with the chest kept flat, for the chest-up goal (MYS-68; P7n part 3 measured the open-side reading).

The clips are scored afterwards. The two behind-server goals, MYS-67 and MYS-68, wait on this session. Tracked as MYS-69.

> **Scoring note (Dec 12).** The captain filmed six clips with the iPhone Camera app (`backend/tools/calibration_data/p7g_court/`, gitignored): four from behind (normal 4, toss left 4, toss right 4, racket across 3) and two from the open side (normal 3, chest kept flat 4, filmed in place of the behind-view chest-flat clip). Keypoint and detection fixtures are committed; `backend/tools/p7g_court_score.py` reprints every number below. Record: `phases/2026-12-12-p7g-on-court-session/validation.md`.
> - **Counts.** The engine counts all six right except the open-side normal clip, which opens with 5.5 s of camera set-up that reads as a fourth serve (the row is non-blocking). The chest-flat file name says three serves; the footage holds four. Toss-left and toss-right hold four each, one more than planned.
> - **Toss range (P7e).** It flags all four tosses too far right (reads 0.57 to 0.90 against the 0.14 edge) and two of the three measurable far-left ones (-0.29, -0.40; the third reads -0.04, inside the range, and the fourth has no ball found). It also flags all four normal serves (0.16 to 0.40), so the range cannot tell a normal serve from a mild toss right; the deliberate right tosses still read past every normal serve. The range is not changed here.
> - **MYS-67 (racket across at trophy pose).** Racket height above the nose reads 0.46 to 0.80 on normal serves and -0.36 on the one racket-across serve whose box exists at the trophy frame, but the box is missing at that frame on 2 of 3 faulty serves, and one frame later a normal serve's racket is already as low (-0.20) as the racket held across (-0.16). It does not separate yet, so the goal stays unbuilt.
> - **MYS-68 (chest, open side).** Chest to the sky reads 1.4 to 4.0 degrees back on normal serves and -2.8 to 3.3 on chest-flat serves. The medians differ by 3.9 degrees (the lab's reading error is 1.5), but the ranges overlap and none reaches the 15-degree target, so at that target the goal cannot tell the two apart. Four and three serves are too few to set a different target.
> - **Still open.** The captain's own two Assessment imports (P7d), Set Goal from behind on court (P7e) and the P7f screens and icon on the iPhone: none ran on court because the app was not used.

**Release.** v0.3.0 carries P7d, P7e, P7f, P7h and P7j, plus the Local Network fix (MYS-91). It is cut from develop once the P7g clips are scored (MYS-92) and the Local Network fix is merged, as MYS-93 tracks. Main holds P7h's first piece (PR #46) until this release, so the release takes develop's side in the eight files that conflict with it.

### Phase P7h — Rule Calibration from Pro Footage (2D) ✅

Calibrates behind-the-server rules against real pro serves instead of one coach's clips. Piece 1 builds the evidence and changes no app behavior: committed keypoint and detection fixtures for pro serves filmed from behind, hand-labeled phases in `backend/tools/pro_phase_labels.json`, `tools/analyze_angles.py` extended to measure any label file and fixture set, and a step-zero report in `phases/2026-12-04-p7h-rule-calibration-pro-footage/validation.md`. Piece 2 changes thresholds and units and carried the careful review.

**Step-zero outcome.** No side-on pro serves were found, so the pro range covers the behind view only. Behind footage: 9 Alcaraz and 11 Shelton serves (the plan asked 12 each; Alcaraz is one under the 10 the plan treats as usable). The four extra pros are not built. Wider footage search: MYS-76.

**Piece 2 outcome.** The 8 distance rules now read in torso lengths (the frame-fraction readings stay in the engine only as the raw readings the torso forms divide and the calibration tools call). The 7 behind-server rules that at least 10 fitted pro serves read take the pros' spread widened by the measuring error; the rest are converted. Only 20 pro serves and no side-on footage exist, so no open-side rule was re-fitted, toss left/right was not re-scored (the ball was found in 1 of 20 pro serves), and two planned checks are not built: chest up (the captain chose to measure the plan's reading and add the goal only if it worked; it did not, see validation.md) and the open-side racket drop check that reads no ball (P7j skips it for now; footage search MYS-76). Detail: `phases/2026-12-04-p7h-rule-calibration-pro-footage/validation.md`.

**Open items.** Side-on footage (MYS-76): square open-side practice clips exist for both pros, and open-side fixtures now hold 5 Alcaraz and 4 Shelton serves, short of the 10 per angle P7i needs. Release timing on far-end pro clips (MYS-77), which P7i's gate needs. The open-side racket drop check for shadow swing, which P7j skipped (MYS-85). Chest up and racket side at trophy pose (MYS-68 and MYS-67), both behind-server goals that wait on P7g. The goal-met fix (MYS-80), folded into P7j. Chest to the sky is also being measured from the open side (MYS-103), beside P7g's behind-view chest-flat clip for MYS-68, because a behind camera sees the arch only as a slightly shorter torso.

### Phase P7i — Mimic a Pro (2D) ⬜ behind the server first; open side waits on side-on footage

Lets the user pick a professional to mimic in Pro 2D setup. Each pro is a profile of target bands measured from their footage. Results show how far the user's serve sits from that pro at each checkpoint, and how each stretch of the user's movement compares with the pro's, so the user can follow the pro's body positioning and movement. Standard, meaning today's rules with no pro, stays the default. Lite does not change. Closeness shows as the gap, the grade and the pro's dashed skeleton. The pros shipped first are Carlos Alcaraz (right-handed) and Ben Shelton (left-handed, footage mirrored). Timing and coordination feedback is its own phase after this one, P7k.

**Why measure before building.** Pro differences can be smaller than one player's serve-to-serve spread. Alcaraz's one open-side serve falls inside the range of four other reference serves on 6 of 7 checkpoints that need no ball; the exception is toss arm straight at release (178° against 147–174°). The captain's 18 behind-server serves spread 46–93° on the trophy elbow angle (SD 16°). Part 2 therefore gates everything after it.

> **Step-zero preview, not the step-zero report.** Measured with the project's own code on P7h's 16 fitted pro serves (7 Alcaraz, 9 Shelton), the pros differ beyond their bands on 2 of 7 checkpoints that need no ball. If the bands may not overlap at all, only 1 separates. Part 2 stops if fewer than 2 separate, so the preview meets that line at 2 and falls below it at 1. Only toss arm from vertical at trophy pose is clear; elbow to torso at trophy pose clears by 6%, on foreshortened readings. The builder may define the band differently.

**Scope and order.** Behind the server comes first; the open side joins each part when side-on footage arrives. The behind view has court-level footage for both pros, from before the start to after contact: 9 Alcaraz serves and 11 Shelton serves. Alcaraz's 9 is one short of the 10 per angle that the open-side count is measured against, so step zero decides whether the behind view is enough for a profile. Movement comparison is part 6 of this phase, with US Open pros in part 7. Timing and coordination feedback is P7k.

**Parts, built in order.**
1. **Roadmap edit and Linear project.** Done: PR #45 and MYS-71. The post-P7j roadmap review changed this section: positions stay in this phase, movement joins it as part 6, and timing moves to P7k. The Linear issues are MYS-72 to MYS-75, MYS-84 and MYS-85.
2. **Pro footage and profiles, behind the server first** (built, careful review, MYS-72; step zero in `phases/2026-12-11-p7i-mimic-a-pro/validation.md`: 2 of 7 included checkpoints separate the pros, none when the match bands may not overlap at all). New `backend/tools/pro_profile.py`, reusing `analyze_angles.py`'s metric code and its `nearest_frame` labeled-frame lookup. Hand-checked phase labels in `backend/tools/pro_phase_labels.json`. Profiles in `backend/pros/<pro_id>.json` hold the name, source handedness, mirrored flag and footage dates; per view and rule id, the sample size, median, spread, match band, close band and an included flag; per phase, a median skeleton in torso units. Keypoint fixtures are committed for tests; footage stays out of the project. Two serves per pro per view are held out. **Step zero:** the step-zero report gives each pro's median and band per checkpoint for each view, and which checkpoints separate the pros. If Alcaraz and Shelton differ on fewer than 2 checkpoints beyond their bands, the builder stops and reports before any app screen. Per-pro positions stay court-level: only footage from court level counts in this part, and part 7 adds US Open pros from the toss release on. Only Alcaraz's 2026 motion counts. The open-side profiles follow when side-on footage arrives (MYS-76).
3. **Engine pro layer** (built, careful review, MYS-73; notes in `phases/2026-12-11-p7i-mimic-a-pro/validation.md`). `ServeContext.pro`, and `pro_id` on `/v1/analyze` and `/v1/goal/session/chunk`. An unknown pro, or one with no profile for the view, returns 400, like the goal view check. The response gains `pro_comparison`: per checkpoint, rule id, phase, measured value (torso units for distances), pro target, match and close bands, grade and direction. It covers passing checkpoints too. Without `pro_id` the response is unchanged. Rules load as before: the pro is a lookup layer, not a copy of the rules.
4. **Pro picker and match results in the app** (built, MYS-74; notes in `phases/2026-12-11-p7i-mimic-a-pro/plan.md`). A Mimic picker in Pro 2D setup beside the camera angle: Standard, plus the pros with a profile for that angle. The Assessment results header shows the pro's name and match count, with one row per checkpoint: your median, the pro's target, the gap with its direction, and the grade. The dashed skeleton, scaled to the user's torso and pinned at mid-hip, is drawn if chosen. History replay shows the same.
5. **Set Goal toward a pro** (MYS-75). The goal list for the angle shows the pro's target. A pass is inside the pro's match band. The spoken cue names the gap, for example "Elbow 14 degrees lower than Alcaraz." **Built** (`phases/2026-12-11-p7i-mimic-a-pro/plan.md`, "Part 5"): the Mimic picker shows in Set Goal too; a goal the pro's profile leaves out scores as Standard.
6. **Movement compared with a pro** (built after parts 2 to 5). It replaces the earlier single part 6 and has three pieces.
   - **6a. Movement layer** (careful review, MYS-84). The engine places five events from the body, so shadow swing works too: start (0.4 s before the toss leaves the hand), toss release (the toss hand rising past the nose), trophy pose (the front knee's deepest bend), racket drop, and contact (the hitting wrist's highest point). Two stretches are compared: start to trophy pose, and trophy pose to contact, each resampled to a common length. A pro's profile gains a median curve and a band per point for each graded feature, built from the court-level serves, and the pro's median moving skeleton in torso units. The response gains `pro_comparison.movement`: per stretch and feature, the gap, the pro's own spread, the grade and where the largest gap falls. Graded features are those that repeat within a pro in the US Open measuring (ICC 0.35 or more): knee bend, feet gathering, trunk side lean, hips over the front foot, toss arm, hip-shoulder separation and shoulder coil (both read from the shoulder line in the behind view), and toss release to trophy pose time. Ankle rise and the arms after racket drop are drawn but not graded. Racket drop to contact, about 0.08 s, is not timed. No 3D lifting runs: it recovers about a third of the depth, and the behind view reads coil as well without it. **Step zero:** each pro's held-out serves grade match or close against their own profile, and at least 2 features grade off between Alcaraz and Shelton; otherwise the builder stops before 6b. It also reports whether the body-placed release serves the release-timing gate (MYS-77). **Built, step zero stopped:** `app/engine/movement.py` and `tools/pro_movement.py`; each pro's held-out serves grade match or close against their own profile, but one feature grades off in both directions (two by the looser either-direction reading), so the builder stopped before 6b (`phases/2026-12-11-p7i-mimic-a-pro/validation.md`, "Part 6a"). The body-placed release is within one frame on 10 of 20 labeled serves (the detector: 4 of 20) and no worse than 0.165 s (0.660 s).
   - **6a2. Hitting arm and body lean** (careful review, MYS-100). Four more behind-view readings, added to the 6a layer with the same grades. The hitting forearm's angle from vertical is graded over start to trophy pose and only drawn from trophy pose to contact. The hitting elbow's height above the shoulder (torso lengths) is graded at trophy pose. Body lean over the front foot (the front ankle-to-nose line's lean from vertical, degrees, positive toward the image's left like trunk side lean) is graded over start to trophy pose and at trophy pose. Shoulder tilt (front minus back shoulder height) is drawn, not graded: a phone 3 to 8 m behind and 0.8 to 1.5 m high moves it by up to 0.14 torso lengths at the median (0.24 at the 90th percentile), more than the pros' 0.08 spread. A new trophy-pose grade reads the start stretch's last point against the pro's median and spread there, with 6a's ratios, beside the curve grades in `pro_comparison.movement`. Trunk side lean from 6a stays; elbow angle and upper arm stay ungraded; there is no toss reading. **Built, step zero passed:** four graded readings grade off both ways between Alcaraz and Shelton (6a found one), and every held-out serve grades match or close against its own pro (`phases/2026-12-11-p7i-mimic-a-pro/validation.md`, "Part 6a2"). Open-side trunk lean waits on side-on footage (MYS-76).
   - **6b. Side-by-side replay** (MYS-95). Each serve's clip is kept with its session, trimmed from 1 s before release to 0.3 s after contact, about 1.5 MB a serve, and deleted with the session. It plays beside the pro's moving skeleton (skeleton points only, never pro video). Both start from the toss release in real time, with each one's events ticked on one timeline. A switch lines up the phases; slow motion and scrubbing are included. It opens from Assessment results, the end of a Set Goal session and history. **Built (MYSE-97):** each serve keeps its clip (1 s before the release to 0.3 s after contact, 720p, in app storage, deleted with the session) and a replay screen plays it with the user's skeleton beside the pro's moving skeleton, both from the release in real time, events ticked on one timeline, a "Line up phases" switch, 0.25x and scrubbing, from Assessment results, Set Goal and history. Only start to trophy pose is graded in the app; the replay shows no grades yet. Shelton's racket drop is never ticked or used to line up.
   - **6c. Set Goal: move like a pro** (MYS-96). One target per stretch, for example "Move like Alcaraz, start to trophy pose". A pass is every graded feature of the stretch inside the pro's match band. The spoken cue names the largest gap, for example "Knees bend later than Alcaraz". Start to trophy pose runs in shadow swing; trophy pose to contact needs a racket in hand (MYS-88). The session ends on the replay. **Built** (`phases/2026-12-11-p7i-mimic-a-pro/plan.md`, "Part 6c"): with a pro picked the goal list adds one "Move like <pro>" goal per stretch the profile holds (a US Open pro's is toss release to trophy pose); a shadow swing shows a Racket in hand switch and lists trophy pose to contact only with it on; the session opens the replay of its last swing beside the pro. Measured on the 20 labeled pro serves, a pro's own serves pass start to trophy pose 6 times of 20 and trophy pose to contact 14 of 20, and trophy pose to contact passes the other pro's serves 11 of 20: the "every feature a match" rule is strict, and that stretch does not tell the two pros apart. The one Set Goal shadow-swing session at home with a movement target is the captain's step.
7. **US Open pros** (MYS-97, after 6a and part 4; built). Also offers the US Open pros with 30 or more grade-3 serves that read cleanly, from the toss release on, behind view only: 42 pros besides Alcaraz, who keeps his court-level profile. Positions use the 5 of 7 checkpoints that agreed for Alcaraz when the US Open data was first measured (trophy elbow-to-torso and contact hip angle are left out). Movement uses 6a's events and features on the dataset's levelled behind-the-server projection. The profiles cover no start stretch, so a US Open pro offers trophy pose to contact and a new release to trophy pose stretch (with the release to trophy pose time and the trophy-pose readings) and no more. Left-handers are mirrored by the tool; the two players on its left-hander list have fewer than 30 serves that read cleanly, so no shipped pro is mirrored. The numbers are credited to the dataset's authors under CC BY 4.0, in each profile, the app's bundled list and a line under the Mimic picker. Per-pro positions from court-level clips stay as in part 2. Notes: `phases/2026-12-11-p7i-mimic-a-pro/validation.md`, "Part 7".

**Grading and measuring.** Grades come from the median of the session's serves: inside the pro's band is a match, within twice the band is close, beyond is off. A band is never narrower than measuring error; P5 found one frame of phase timing moves the hip angle 15–20°. Distances are divided by the player's torso length, because pro clips are zoomed differently. Angles compare as they are. A pro is a layer over today's checkpoints, not a copy of the rules, so a profile can leave out a checkpoint where the pro is inconsistent.

**Footage and assets.** The builder finds public practice-court and fan clips, measures them on the Mac, and keeps the footage out of the project like the other calibration footage. Where a site needs the captain's sign-in, the builder asks. Only numbers and skeleton points ship in the app, never pro video or photos. If the app is ever published, naming real players needs a check first. Shelton's footage is mirrored and his left and right joint names are swapped, because the app supports right-handed servers only.

**Rule-variant layout (chosen by part 3).** `rules.json` keeps one copy of each rule per view and no other axis copies rules. The axes resolve in the order view, then mode, then serve type, then pro, each as a lookup: view and swing pick the rules (`rules.active_rules`), a serve type would pick a threshold set the same way, and the pro is a layer of bands keyed by view and rule id in `backend/pros/<pro_id>.json` (`app/engine/pros.py`). P10's 3D mode and P14's serve types follow this: add a lookup, never a copy of the rules. P7j added no variants: shadow swing skips existing checks instead.

**Waiting and coordination.** The footage search (MYS-76) found square open-side clips for both pros; their fixtures hold 5 Alcaraz and 4 Shelton serves (P7h validation.md, "Open-side pro serves"), short of 10 per angle. Part 2 builds the behind view now. Release timing on far-end pro clips (MYS-77) stays a gate for the whole phase. The US Open measuring (MYS-83) is done, so part 6 no longer waits on it; part 6 is built after parts 2 to 5. The open-side racket drop check that P7j skipped (MYS-85) waits for side-on footage. P7j (shadow swing) changes which checkpoints run, by skipping the ones that read the ball or release, and adds no rule variants.

**Gate.** `scripts/verify.sh backend` and `scripts/verify.sh ios`; the step-zero report for each view; each pro's held-out serves grade match on most included checkpoints; one on-court Assessment with a pro picked; one Set Goal shadow-swing session at home with a movement target. Release timing on far-end pro clips (MYS-77) comes first, and the open-side gate waits for side-on footage (MYS-76). Tests use realistic fixtures from the pro clips, and each is shown failing against broken code. Tracked as the Linear project "Phase P7i — Mimic a Pro (2D)".

### Phase P7j — Shadow Swing (2D) ✅

Lets a player practise at home without a ball. Pro 2D setup gets a Swing choice, Court or Shadow swing, for Assessment and Set Goal, saved on the session like the camera angle. Shadow swing drops the ball rules, the release phase and every check that reads the ball. Court sessions and Lite do not change.

**Checks.** The open side keeps 5 of 9 checks (3 trophy pose, 2 contact); the behind server keeps 6 of 10 (3 trophy pose, racket depth, 2 contact); P7n part 1 later switched the hip drive check off in both views. Set Goal keeps 5 of 9 open-side goals and 3 of 5 behind-server goals. The open-side racket drop check is not built: both open-side racket drop checks read the ball, and no body reading there is steady yet (13 swings). Side-on pro footage (MYS-76) is the place left to look.

**Wording.** Results and history say swing rather than serve, show trophy pose, racket drop and contact, and label the session Shadow swing. A Set Goal pass says "Nice swing, goal met."

**Known limit, later work.** On swings filmed without a racket, racket drop can land on the trophy pose frame, before the arm drops (2 of 6 frame-read home swings), so the Racket drop picture in shadow results can be wrong there. No cue is wrong: no racket drop check runs without a racket. Racket-free racket drop detection is later work, since phase detection is outside this phase.

**Goal fix.** A Set Goal goal that cannot be measured is no longer counted as met. It is MYS-80, folded in because the racket-depth goal needs it.

**Rule-variant layout.** P7j adds no rule variants: shadow swing skips the checks that read the ball or release and keeps one copy of every other rule. The first phase that adds a rule variant picks the layout.

**Careful review.** The shadow-swing scoring, which runs inside every Pro 2D scoring call.

**Gate.** `scripts/verify.sh backend` and `scripts/verify.sh ios`; the count of 3 on the two practice-swing corpus clips in shadow mode; court-session phases and counts unchanged on both corpora; one short home clip per angle, filmed by the captain before shipping; one iPhone Set Goal shadow session at home. Tests name this phase as their intent and are shown failing against broken code. Tracked as the Linear project "Phase P7j — Shadow Swing (2D)" (MYS-78 to MYS-81).

> **Outcome note**: P7j merged into develop in PR #52. The Swing choice is not kept across launches: the app opens on On court each time, as the captain chose after review, so a player back on court is not scored as a shadow swing by accident. The home clips and corpus counts are recorded in `phases/2026-12-07-p7j-shadow-swing/validation.md`. Its findings:
> - MYS-80 also changed Set Goal: a goal that cannot be read is no longer counted as met. On the open-side corpus clip, a practice swing with the ball held in hand now says "Couldn't see the ball — keep it in view" for the toss goals, where it used to say goal met. Court Assessment results do not change.
> - Racket drop can land on the trophy pose frame on swings filmed without a racket (2 of 6 frame-read home swings). No racket drop check runs without a racket. The limit has no phase yet: Backlog issue MYS-88.
> - The open-side racket drop check was not built. It is Backlog issue MYS-85 in P7i's project and waits for side-on footage (MYS-76).
> - Not recorded: the one iPhone Set Goal shadow session at home (MYS-81, In Progress).

### Phase P7k — Timing and Coordination (2D) ⬜ part 1 may start before P7i; part 2 waits on P7i part 6

Adds timing and coordination feedback to Pro 2D Assessment. Over 5 to 10 serves, Assessment compares the user's timing with pro standards: how long release to trophy pose takes, when the back foot comes up, and whether leg drive and trunk turn start together into racket drop. Results say which stretch of the serve is early or late against the pro.

**Why its own phase.** P7i grades positions and movement stretches. Timing grades when stretches start and how they overlap, so it needs its own standards and grades. Part 1 only adds a tool and a numbers file, so it may start before P7i. Part 2 waits for P7i parts 6a and 6b, because it reads the same events and opens the same replay.

**Evidence.** Hand-labeled phase times on develop, medians per player. Release to trophy pose: Alcaraz 0.54 s (9 serves), Shelton 0.34 s (11), the captain 0.54 s (18). Trophy pose to racket drop: 0.28 s, 0.29 s and 0.24 s. Racket drop to contact: Alcaraz 0.06 s, Shelton 0.11 s and the captain 0.14 s. Labels are precise to about one sampled frame (0.03 to 0.07 s), so the racket drop to contact gap is close to the labels' precision. The pro clips are 60 fps; most of the captain's are 30 fps. Sources: `backend/tools/pro_phase_labels.json` and `backend/tools/behind_server_phase_labels.json`.

**Parts.**
1. **Pro timing standards** (MYS-86). A tool reads the 2024 US Open serves (git-ignored) with part 6a's events. Per tour and gather style, it writes the middle 80% of pro medians for six measures, each widened to at least one pose (0.067 s): back foot arrival, toss release to trophy pose, trophy pose to racket drop, toss release to contact, shoulders starting to turn, and shoulders against leg drive. Pinpoint means the back foot arrives 0.3 s or more before contact. Standards ship as numbers, credited to the dataset's authors under CC BY 4.0. **Step zero:** each measure's error on the 20 labeled pro serves and the player's 18. **Built:** `backend/tools/pro_timing_standards.py` wrote `backend/pros/standards/timing.json`; it places events from the 3D body itself, as MYSE-74 did, since part 6a is not built. Women who gather late have no band (two pros with 10 serves); the step-zero report is in `phases/2026-12-11-p7k-part-1-pro-timing-standards/validation.md`.
2. **Timing in Assessment** (careful review, MYS-98). `timing_comparison` on the Assessment response for 5 to 10 serves: the session median, the pro band, and early or late only outside the band. Results show each measure as a dot on the pro band; tapping one opens the part 6b replay. A Pro 2D setting picks the tour. Racket drop timing on swings without a racket waits on the racket-free limit (MYS-88).

1b. **Knee pause, the seventh measure** (measured by MYS-103; MYS-105). The front knee within 8 degrees of its deepest bend, from 0.4 s before ball release to contact, as the time it stays there. Fixtures: Alcaraz 0.133 s (9 serves), Shelton 0.167 s (11), the player 0.20 s (18); labeled and body-placed events agree. On 3,228 of 3,286 US Open serves read at the app's 15 poses a second, the middle 80% of pro medians is 0.133-0.267 s for men (44 pros; pinpoint 0.133-0.287, late 0.133-0.334) and 0.080-0.200 s for women (43 pros). Women who gather late (2 pros) get no band. Where samples fall moves one serve's pause by a median of 0.067 s and a p90 of 0.133 s, so the band is at least 0.133 s wide (two poses); the session median clears that error. It is graded on the session median and flags only a pause longer than the pro band; a short pause is not a fault, and it is not a Standard check. The player reads 0.23 s at the dense rate, inside the band. **Built:** `pro_timing_standards.py` writes `knee_pause` into `timing.json` per tour and style, plus an `any` style over every serve of a tour (the bands above); 3,237 serves kept. The women's band is 0.070-0.204 s, widened to the two-pose floor from the planning run's 0.080-0.200 s.

**Gate.** `scripts/verify.sh backend` and `scripts/verify.sh ios`; timing grades on each pro's held-out serves; one on-court Assessment with timing shown. Tests use realistic fixtures, and each is shown failing against broken code.

### Phase P7l — Serve Speed (2D) ⬜

Shows each serve's speed in Pro 2D Assessment and Set Goal, from the behind-server video, checked against a radar. No affordable device reads spin reliably (research: MYS-90). Spin type and axis tilt come from the same flight fit, with rpm only as a rough band.

**How.** The behind-server clip already shows the far court. The court lines (baseline, service line, center line) give the camera's position. The ball is tracked from contact toward the net, and a flight model with gravity and air drag is fitted from the contact point to the tracked positions. The result is the speed leaving the racket, the number a radar reports, in km/h or mph.

**Step zero: measure before building.** One court session filmed from behind at 60 fps or faster, with a radar reading for each of about 20 serves. The video speed ships only if it lands within 5 km/h of the radar on held-out serves. If it misses, the phase imports the radar's readings instead (its app exports a spreadsheet), paired with serves by clock time. Tracked in the Linear project "Phase P7l — Serve Speed (2D)" as MYS-94.

**Spin from the flight.** After speed passes, the same fit adds a sideways and an up-down bend. Side spin bends the flight sideways; topspin makes it dive faster than gravity and drag explain. From those, the phase reports spin type (flat, slice or kick) and the axis tilt, with rpm only as a band. Spin around the flight line bends nothing and is not read. Check: about 30 serves the player labels flat, slice or kick; the type must match on at least 4 in 5 held-out serves. Rpm is shown only if it agrees with a frame count of a marked ball filmed at 240 fps close to contact.

**Capture.** Pro 2D records at 720×1280, 30 fps. At 30 fps the first 0.3 s of flight is 9 frames; at 60 fps, 18. Filming faster for the ball keeps pose sampled at 30 fps, so serve counting stays as tuned.

**Ball tracking.** The current detector (`yolo11n` at full size) finds the served ball in about 60% of frames in the first 0.3 s after contact. A tennis-ball tracker is the fallback if the fit needs more points.

**What players see.** Speed for each serve on Assessment results and history, and the session's median and best. Set Goal can say the speed after each serve. Pro reference speeds come from the US Open dataset (MYS-83), only if that data reads well.

**From the serve videos** (MYS-104). Three additions from the first serve video, built only after step zero passes: speed shown as the result of the shoulder whip, which 2D cannot read directly; launch angle from the same flight fit, for "throw up, not out"; and a find-your-toss session that relates toss spot and trunk lean to speed and offers the player a personal toss band.

**Scope.** Behind view only; the open side is checked later. Requires P7b and P7d. Lite is untouched.

**Gate.** `scripts/verify.sh backend` and `scripts/verify.sh ios`; the step-zero report against the radar; one on-court Assessment with speeds shown.

### Phase P7m — Serve Fundamentals (2D) ✅

Adds two serve fundamentals that nearly every pro shares and the player misses, as Standard checks from behind the server. They show in every Pro 2D Assessment, with or without a pro, and in shadow swing. Lite, the open side and Set Goal do not change.

**Why.** The Standard checks already follow the Kovacs and Ellenbecker stages and the pro ranges of P7h. Measuring the 2024 US Open pros, the two court-level pros and the player's 18 serves at release, trophy pose, racket drop and contact found two more readings where nearly every pro sits on one side and the player on the other, and where the serves of both court-level pros agree with the US Open data.

**The checks.** Both read the hitting wrist against the nose, in torso lengths (`y_diff_torso`), and read the body only.
- Hitting arm low at trophy pose (minor, `behind_server_trophy_hitting_hand_low`): passes at or below the 90th percentile of the US Open pros' medians, widened by the measuring error. Cue: "Let your hitting arm rise with your legs: keep the hand low as your knees bend most."
- Full reach at contact (major, `behind_server_contact_full_reach`): passes at or above the lowest of the 20 court-level pro serves, less a margin. Cue: "Reach up to full extension at contact." The band comes from the court-level serves because the US Open lifter puts a contact hand about 0.45 torso lengths lower than the court clips show for the same pro.

**Step zero and the perspective check** are in `phases/2026-12-11-p7m-serve-fundamentals/validation.md`: pass counts on the 20 labeled pro serves, the player's 18 and the US Open pros, and how far a phone 3 to 8 m behind and 0.8 to 1.5 m high moves each reading. The tool is `backend/tools/serve_fundamentals.py`; it records the numbers behind the two thresholds in `backend/pros/standards/fundamentals.json`.

**Not built (measured, left out).** Shoulder tilt at trophy pose (13 of 87 pros tilt as little as the player), leaning left at trophy pose (one court pro is outside the US Open range), front knee bend at trophy pose (everyone passes, the player included), back leg straight at contact (the player matches the court pros) and trunk lean at contact (the hitting-shoulder-up check covers it).

**Gate.** `scripts/verify.sh backend`, `ruff check .`, the step-zero report, and tests on the real fixtures, each shown failing against broken code. Careful review: changes which cues every Pro 2D behind-server Assessment shows. Tracked as the Linear project "Phase P7m — Serve Fundamentals (2D)" (MYS-99).

> **Outcome note.** Both checks shipped behind the server (hand low `lte -0.10`, full reach `gte 0.85`); every one of the 20 court-level pro serves passes both, and the player's serves pass 9 of 18 (hand low) and 2 of 18 (reach); 80 of 87 US Open pros pass hand low. Calls that differ from the plan are in `validation.md`: the widening for reach is the phone-position shift (0.114), because P7h's contact error (0.55) would pass every serve the player makes, and hand low's P7h widening (0.117) moves its band from the lab's -0.22 to -0.10, which lets 5 more of the player's 18 serves pass. The phone-position shift for hand low (0.136) exceeds that margin, so the tool reports it as a separate gate that reads OVER.

### Phase P7n — Coaching Cues from Serve Videos (2D) ⬜

Brings concepts from coaching videos into the Pro 2D cues. **Why.** The first video is Fault Tolerant Tennis, "Simple Serve Progressions – From Beginner to Advanced" (YouTube m1NBdd3Bigg, Aug 2025). Its 16 concepts: 5 the app already checks, 4 new 2D readings (measuring plan MYS-103), 3 that need P7l's speed (MYS-104), and 4 that can only be a cue or drill. Tracked as the Linear project "Phase P7n — Coaching Cues from Serve Videos (2D)".

**Parts.**
1. **Cue wording and hiding hip drive at contact** (careful review, MYS-101). Adds "reach with your trunk, don't shrug" to the full-reach and shoulder-up cues, and the reaching and jamming wording to the ball-in-front cue. Hides hip drive at contact in both views, in Assessment, history, the Set Goal goal list and the pro comparison. The captain has little confidence in it, and P7h found no published counterpart. The two rules (`contact_left_hip_angle`, `behind_server_contact_left_hip_angle`) stay in `rules.json` switched off with a flag; they return only if a source such as Kovacs or a coaching video supports them. The rule counts the roadmap records become 8 on the open side and 11 behind.

   > **Outcome note.** Built. Reworded: full reach and shoulder up from behind and shoulders stacked from the side now say "trunk" and "without shrugging"; the ball-in-front cue says a toss behind you jams the shoulder and one you reach for loses the whip; the toss left and right words are unchanged, and no cue mentions the wrist. Hip drive: both rules carry `enabled: false` and a note in `rules.json`, and `active_rules` leaves them out, so `/v1/analyze`, Set Goal chunks, shadow swing and the pro comparison never score them. The pro profiles keep their hip numbers. In the app, the open-side goal list drops "Hip drive at contact" (8 goals; 4 in a shadow swing), and Assessment results, history and the history row's cue count skip a hip drive cue saved before this change. A goal naming a hip rule is refused. Without the hip row, the held-out pro tallies through the engine fall from 10 match and 4 close to 9 and 3 for Alcaraz, and from 8, 2 and 4 off to 7, 1 and 4 off for Shelton; no threshold or other grade changed.
2. **Drill lines and leg-row order** (MYS-102, after P7i part 4, MYS-74). One drill line under each cue. The pro comparison lists its knee, feet and hip rows after the arm and toss rows. The chest-to-the-sky drill waits for the chest goal in part 3.

   > **Outcome note.** Built. `backend/drills.json` holds four drills from the video and the rules each sits under: service-line whip under shoulder up and shoulders stacked, upward throw under full reach, pull the arm back under the hitting elbow and hitting hand cues, toss spots under every toss rule. `/v1/analyze` cues carry `drill_id` and `drill` (null when a rule has none). The app reads the same table from the bundled `Drills.json` (written by `backend/tools/export_app_drills.py`, checked by a test) and shows one line under the cue in Assessment results, the Most frequent list, history and the Set Goal goal list. Chest to the sky and racket depth have no drill. Leg rows: no knee, feet or hip checkpoint is on, and the app does not draw movement rows yet (P7i part 6b), so the order lands in the response: `pro_comparison.movement` lists the front and back knee angle, feet apart and hips over the front foot rows after every other row in each stretch. Hide until pass was not chosen.
3. **Chest to the sky goal** (measured by MYS-103; MYS-106). A Set Goal goal read from the open side as the most backward neck-over-pelvis lean from 0.2 s before trophy pose to contact. It passes at the chosen target, 15 degrees (10 was the alternative). Goal-only, never a fault check. Measured: pros reach 6.5-30.8 degrees back (Alcaraz 6.5-29.1, Shelton 22.2-30.8); the player reaches 9.8 back to 0.5 forward, median 5.8 back over 34 serves; 7 of 9 pro serves meet 15 degrees and none of the player's. On the app's own phases at the app rate this reading stays within 1.5 degrees of the dense labeled reading. The chest view is the open side only: the P7g chest-up and chest-flat shots and MYS-68's check move there, and the behind-view torso-shortening retry is dropped (the player's 0.90-1.05 sits inside the pros' 0.52-2.40). Built: rule `chest_to_the_sky` (`goal_only`, with a `window`) in `backend/rules.json`, and a "Chest to the sky" Set Goal entry. On the nine pro serves at the fixtures' 30 samples a second with labeled phases it reads within 1.5 degrees of the dense value; on the engine's own phases at 15 samples a second one serve (Alcaraz, 8.3 dense) read 10.5, so the 1.5-degree claim holds for labeled phases only. Its on-court check waits for P7g's open-side chest-flat and chest-up serves (MYS-83), which must differ by more than 1.5 degrees.

**Measured and not built** (MYS-103).
- **Shoulder shrug.** Ear height above the shoulder, in torso lengths, from standing to contact. From behind the gap falls with the reach at contact: pros drop 0.30-0.59 (Alcaraz median 0.42, Shelton 0.49) and the player 0.04-0.19 (median 0.12), the wrong direction for a shrug fault. From the open side pros (0.17-0.41) and the player (0.09-0.37) overlap. The "don't shrug" wording in part 1 stays as written.
- **Lean at trophy pose or racket drop.** Not readable: one pose moves it 7.5-15 degrees at the app rate, and the engine's racket-drop frame lands up to 0.3 s off, which moves it up to 34 degrees (the trophy frame lands up to 0.17 s early on Shelton, 6-9 degrees). Part 3's most-backward window avoids both.

**Scope.** Lite is untouched.

**Gate.** `scripts/verify.sh backend` and `scripts/verify.sh ios`.

**Pro 3D Mode Foundation (P8–P9)** — adds a stereo rig and true 3D angles for Mode 3 (Pro 3D). Mac + two USB webcams; no Jetson hardware needed. Benefits from P7b, which establishes per-view rule sets and angle selection before a second physical camera is introduced.

### Phase P8 — Stereo Camera Rig & Calibration ⬜

Two USB webcams on the Mac; OpenCV stereo intrinsics/extrinsics calibration (`cv2.calibrateCamera` per camera, then `cv2.stereoCalibrate`); synchronized dual capture; calibration matrices saved to `stereoCalibration.json` and loaded at backend startup. Introduces `backend/tools/stereo_calibrate.py`. Proves the stereo geometry without any Jetson hardware — the iPhone shifts from primary camera to controller and display on this path.

**Extends the mode-selector to three-way.** Adds **Pro 3D** as a third option to the Lite/Pro-2D selector built in P6, gating which of the three capture pipelines and coaching modes runs downstream. This must not alter the Lite or Pro-2D routes already validated in P6 — the extension adds a third branch to the existing selector, it does not restructure the selector or either existing route.

### Phase P9 — 3D Pose Triangulation & Angles ⬜

Triangulate 2D keypoints from both stereo views into 3D joint coordinates using `cv2.triangulatePoints`. Compute true 3D biomechanical angles — for example, the Kovacs 172° shoulder external rotation target is measured in 3D; 2D projection from a single angle systematically underestimates it. Add `compute_angle_3d` to `backend/app/engine/angles.py` *alongside* the existing 2D `compute_angle` — both functions are retained; rules consume whichever angle source matches the active mode.

**Pro 3D Mode Coaching (P10–P12)** — each phase extends its Pro 2D counterpart; the shared cue UI and goal engine carry over, with the 3D angle source and re-calibrated thresholds as the key differences.

### Phase P10 — Rule Calibration (3D) ⬜

Re-run `backend/tools/analyze_angles.py` against 3D angles from P9 to derive 3D-calibrated thresholds. Add a Pro-3D-mode threshold variant alongside the existing Pro-2D-mode thresholds, as a lookup in the layout P7i part 3 picked (see the note below), not as copies of rules. Pro 3D mode now has rules that exploit the full biomechanical fidelity of triangulated joint positions.

> **Rule-variant layout (chosen by P7i part 3; see the P7i note; P14 and P15 follow it).** Today `rules.json` holds 21 rules, 19 of them switched on: eight open-side and eleven behind-server (the two hip drive rules are switched off by P7n part 1; five of the behind rules were copied from the open side, seven are behind-only), each view getting its own copy of a rule by id. Serve type (P14) and 3D mode (this phase) would multiply those copies: three serve types would make 63. P7i part 3 picked the layout as the first variant landed: no copies, each axis a lookup, in the order view, then mode, then serve type, then pro. 3D angles do not depend on camera view, so the 3D variants may need no per-view copies at all.

### Phase P11 — Coaching Cues (3D) ⬜

Route Pro 3D mode through the same coaching-cue UI introduced in P6, backed by the 3D-calibrated rules from P10. Surface the active mode (Pro 2D or Pro 3D) on the results screen so the user understands which fidelity produced the cues.

### Phase P12 — Goal Library & Set Goal Session Mode (3D) ⬜

Extend the Set-Goal session mode from P7 to Pro 3D mode. Enables goals that only 3D can reliably measure — for example, true shoulder external rotation approaching the 172° Kovacs target — without the projection ambiguity of a single-camera view.

**Enhancements (P13–P16)** — additional capabilities layered on the foundation; each is independently testable and can be tackled in any order.

### Phase P13 — Pose Skeleton Overlay & Live Confidence Check ⬜

Pre-recording skeleton overlay on the live iPhone feed with a joint-confidence warning. (The results-screen keyframe skeleton overlay was delivered earlier in Phase P6c.)

### Phase P14 — Serve-Type Awareness ⬜

Serve-type selection (flat, slice, kick) before recording. Backend applies serve-type-specific rule thresholds. Serve-type variants are a lookup beside the per-mode (Pro 2D / Pro 3D) variants introduced in P10, in the layout P7i part 3 picked (no per-type copies of `rules.json`). Pro-mode only — Lite mode has no rule thresholds to vary.

**First step: a labeling pass (MYS-87).** Set `serve_type` (flat, slice or kick) for the 29 pro serves in `backend/tools/pro_phase_labels.json`, which currently read `unknown`. P14's per-type thresholds need these labels.

> **Rule-variant layout:** P14's serve-type variants use the single layout P7i part 3 chose, as the note under P10 describes (view, then mode, then serve type, then pro). Do not copy each rule once per serve type. P7b's per-view copies already show the cost: 21 rules now, 63 if each serve type copied them.

### Phase P15 — Closed-Side Camera Angle ⬜

Adds the closed-side recording angle as a third single-camera view, reusing what P7b built rather than repeating its investigation. The left/right gate runs first with `backend/tools/left_right_check.py`. Serve counts go in `backend/tools/segmentation_count_ground_truth.json`. Hand-labeled phases go in a new `backend/tools/closed_side_phase_labels.json` with committed keypoint and detection fixtures, as P7b did for behind-server serves. The view is `ServeContext.view = "closed_side"`, the per-session context P7b added. Closed-side rules are copies of the open-side rules under new ids, `closed_side_<id>`, in the layout the note under P10 picks. Per-view detector signals are added only where hand labels show a miss, as the behind-server trophy signal was. Behind-server support and the angle selector were delivered in P7b, so this phase should be substantially smaller than P7b was. Note: the stereo rig added in P8 provides a second *simultaneous* view for 3D triangulation; this phase is about single-camera analysis-angle variants, which remain useful in Pro 2D mode without any stereo hardware.

### Phase P16 — LLM Coaching Cues ⬜

Integrate the Claude API in the backend. Pass rule violations and keypoints to Claude to generate natural-language coaching paragraphs. Displayed as an expandable section below the structured cue list on the results screen. Mode-agnostic within Pro — enriches whichever of Pro 2D / Pro 3D mode is active; not applicable to Lite mode (no coaching cues exist there). Explicitly the lowest-priority feature phase; can be skipped if the structured cue list is sufficient.

**On-Court Deployment (P17)** — the full pipeline is developed and validated Mac-hosted. This phase is a pure portability migration with no algorithm changes.

### Phase P17 — Jetson Orin Nano Migration & On-Court Portability ⬜

Port the proven Mac pipeline to a Jetson Orin Nano for untethered, battery-powered court use. Export RTMPose and YOLO models to TensorRT; move stereo capture from USB webcams to the Jetson's CSI camera ports; run the FastAPI backend on the Jetson over a local court Wi-Fi network or Jetson-broadcast hotspot — no cloud round-trip, all data stays on court. Update `App/Services/BackendConfig.swift` from the Mac LAN IP to the Jetson's address. No backend logic, model, or iOS app changes — only the serving runtime (TensorRT vs. ONNX Runtime) and camera I/O differ. Deferrable: can be pulled forward whenever on-court portability is wanted; everything before it runs identically on the Mac.

**CV Model Rigor Upgrade (P18)** — deferred, lowest priority; doesn't block anything else on the roadmap.

### Phase P18 — CV Model Ground-Truth Accuracy Benchmark ⬜

Extends P3's lightweight baseline with hand-labeled ground truth (keypoint annotations for pose, bounding boxes for racket/ball) on a subset of the real serve footage in `backend/tools/calibration_data/`, computing rigorous accuracy metrics — PCK (Percentage of Correct Keypoints) for pose, mAP/IoU for object detection — rather than P3's ground-truth-free detection-rate/confidence statistics. Explicitly deferred, like P17: can be pulled forward whenever rigorous accuracy numbers are actually needed (for example, before committing to a specific model ahead of the P17 Jetson export). This is the rigor upgrade a future automated CV-model-improvement loop (see `specs/mission.md` Future Differentiators) would need for confident, quantified accept/reject decisions when trialing a candidate replacement model or approach — not scheduled itself, but this phase is a prerequisite for trusting that kind of automation.
