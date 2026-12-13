#!/usr/bin/env bash
# walkthrough.sh — film the app's walkthrough video in a throwaway iPhone Simulator.
#
# Usage:
#   scripts/walkthrough.sh [--clip <file>] [--out <file>] [--pr <number>]
#
#   --clip  serve clip to analyze (default: the first one-serve clip in backend/tools/calibration_data/behind_server)
#   --out   edited video to write (default: walkthrough/walkthrough.mp4 under the temp folder)
#   --pr    after filming, attach the video to this pull request with `gh pr edit --attach`
#
# What it does: creates a throwaway iPhone 17 Pro Simulator on iOS 26.4 (light mode, 9:41 status
# bar), starts the backend from backend/.venv on port 8000, adds the clip to Photos, records the
# screen while the MyServeCoachWalkthrough UI test taps through the app, then edits the recording
# with ffmpeg (analysis wait cut to about 2 s, one caption per step, H.264, under 10 MB). The
# backend and the Simulator are removed on exit, however the run ends.
#
# Needs: Xcode with the iOS 26.4 runtime, Homebrew ffmpeg, a backend venv, and a serve clip. The
# clips are git-ignored and never committed. Not run by CI or scripts/verify.sh.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="$REPO_ROOT/MyServeCoach/MyServeCoach.xcodeproj"
BUNDLE_ID="com.ArcherSoftware.MyServeCoach"
SIM_NAME="MyServeCoach Walkthrough"
BACKEND_PORT=8000
MAX_BYTES=$((10 * 1000 * 1000))

# Seconds of the analysis wait kept at each end of the cut, so the spinner is visible but brief.
ANALYSIS_KEEP_BEFORE=1
ANALYSIS_KEEP_AFTER=1

CLIP=""
OUT=""
PR=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --clip) CLIP="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --pr) PR="$2"; shift 2 ;;
    *) echo "ERROR: unknown option '$1'." >&2; exit 1 ;;
  esac
done

die() { echo "ERROR: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 not found. $2"; }

# A checkout made with `git worktree` has no git-ignored files. Fall back to the main checkout,
# which is where the venv and clips live.
MAIN_CHECKOUT="$(cd "$(git -C "$REPO_ROOT" rev-parse --git-common-dir)/.." && pwd)"
find_in_checkouts() {
  local rel="$1"
  for root in "$REPO_ROOT" "$MAIN_CHECKOUT"; do
    if [[ -e "$root/$rel" ]]; then echo "$root/$rel"; return 0; fi
  done
  return 1
}

need xcodebuild "Install Xcode."
need ffmpeg "Install it with: brew install ffmpeg"
need ffprobe "Install it with: brew install ffmpeg"
need swift "Install Xcode."
xcrun simctl list runtimes available | grep -q "iOS 26.4" \
  || die "iOS 26.4 Simulator runtime not installed (Xcode > Settings > Platforms)."

if [[ -n "$PR" ]]; then
  need gh "Install it with: brew install gh"
  GH_VERSION="$(gh --version | head -1 | awk '{print $3}')"
  [[ "$(printf '%s\n2.99.0\n' "$GH_VERSION" | sort -V | head -1)" == "2.99.0" ]] \
    || die "gh $GH_VERSION cannot attach files to a pull request; need 2.99 or later (brew upgrade gh)."
fi

BACKEND_DIR="$(find_in_checkouts backend)" || die "backend/ not found."
VENV="$(find_in_checkouts backend/.venv)" || die "backend/.venv not found. See CLAUDE.md for setting it up."
if [[ -z "$CLIP" ]]; then
  CLIP_DIR="$(find_in_checkouts backend/tools/calibration_data/behind_server)" \
    || die "No clip folder at backend/tools/calibration_data/behind_server. Pass --clip <file>."
  # A one-serve clip keeps the analysis short; a three-serve clip takes about four minutes.
  CLIP="$(find "$CLIP_DIR" -maxdepth 1 -type f -iname '*_1serve_*' \( -iname '*.mov' -o -iname '*.mp4' \) | sort | head -1)"
  [[ -n "$CLIP" ]] || CLIP="$(find "$CLIP_DIR" -maxdepth 1 -type f \( -iname '*.mov' -o -iname '*.mp4' \) | sort | head -1)"
fi
[[ -f "$CLIP" ]] || die "Clip not found: $CLIP"

# The app reaches the backend at the Mac's LAN address, hard-coded in BackendConfig.swift.
CONFIG_HOST="$(sed -n 's|.*URL(string: "http://\([0-9.]*\):.*|\1|p' \
  "$REPO_ROOT/MyServeCoach/MyServeCoach/App/Services/BackendConfig.swift")"
[[ -n "$CONFIG_HOST" ]] || die "Could not read the backend address from BackendConfig.swift."
MAC_ADDRESSES="$(ifconfig | awk '/inet / && $2 != "127.0.0.1" {print $2}')"
grep -qx "$CONFIG_HOST" <<< "$MAC_ADDRESSES" \
  || die "BackendConfig.swift points at $CONFIG_HOST, but this Mac's addresses are: $(echo $MAC_ADDRESSES). Update BackendConfig.swift (do not commit it) and run again."
if lsof -nP -iTCP:"$BACKEND_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  die "Port $BACKEND_PORT is already in use. Stop that process first."
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/walkthrough.XXXXXX")"
OUT="${OUT:-$WORK/walkthrough.mp4}"
mkdir -p "$(dirname "$OUT")"
BACKEND_PID=""
RECORD_PID=""
UDID=""

cleanup() {
  set +e
  [[ -n "$RECORD_PID" ]] && kill -INT "$RECORD_PID" 2>/dev/null
  [[ -n "$BACKEND_PID" ]] && kill "$BACKEND_PID" 2>/dev/null && wait "$BACKEND_PID" 2>/dev/null
  if [[ -n "$UDID" ]]; then
    xcrun simctl shutdown "$UDID" 2>/dev/null
    xcrun simctl delete "$UDID" 2>/dev/null
  fi
  echo "==> Backend stopped and Simulator deleted. Working files: $WORK"
}
trap cleanup EXIT

echo "==> Creating the Simulator"
RUNTIME="com.apple.CoreSimulator.SimRuntime.iOS-26-4"
UDID="$(xcrun simctl create "$SIM_NAME" "iPhone 17 Pro" "$RUNTIME")"
xcrun simctl boot "$UDID"
xcrun simctl bootstatus "$UDID" -b >/dev/null
xcrun simctl ui "$UDID" appearance light
xcrun simctl status_bar "$UDID" override --time "9:41" --batteryState charged --batteryLevel 100 \
  --cellularMode active --cellularBars 4 --wifiBars 3
xcrun simctl privacy "$UDID" grant photos "$BUNDLE_ID"

echo "==> Starting the backend on port $BACKEND_PORT"
(cd "$BACKEND_DIR" && exec "$VENV/bin/uvicorn" app.main:app --host 0.0.0.0 --port "$BACKEND_PORT") \
  >"$WORK/backend.log" 2>&1 &
BACKEND_PID=$!
for _ in $(seq 1 60); do
  curl -sf "http://127.0.0.1:$BACKEND_PORT/docs" >/dev/null && break
  kill -0 "$BACKEND_PID" 2>/dev/null || { cat "$WORK/backend.log"; die "Backend exited early."; }
  sleep 1
done
curl -sf "http://127.0.0.1:$BACKEND_PORT/docs" >/dev/null || die "Backend did not come up."

echo "==> Adding the clip to Photos: $(basename "$CLIP")"
xcrun simctl addmedia "$UDID" "$CLIP"

echo "==> Building the app and the walkthrough test"
DERIVED="$WORK/derived"
xcodebuild build-for-testing -project "$PROJECT" -scheme MyServeCoachWalkthrough \
  -destination "id=$UDID" -derivedDataPath "$DERIVED" CODE_SIGNING_ALLOWED=NO -quiet \
  >"$WORK/build.log" 2>&1 || { tail -30 "$WORK/build.log"; die "Build failed; full log: $WORK/build.log"; }

now() { perl -MTime::HiRes=time -e 'printf "%.3f\n", time'; }

echo "==> Recording while the test runs"
RAW="$WORK/raw.mov"
# Job control gives the background recorder a default SIGINT, which is how it is told to finish the file.
set -m
xcrun simctl io "$UDID" recordVideo --codec=h264 --force "$RAW" >"$WORK/record.log" 2>&1 &
RECORD_PID=$!
set +m
# Captions are placed relative to RECORD_START, so each poll's delay would move every caption.
for _ in $(seq 1 150); do grep -q "Recording started" "$WORK/record.log" && break; sleep 0.1; done
grep -q "Recording started" "$WORK/record.log" || die "Recording did not start."
RECORD_START="$(now)"

MARKERS="$WORK/markers.txt"
: >"$MARKERS"
TEST_STATUS=0
xcodebuild test-without-building -project "$PROJECT" -scheme MyServeCoachWalkthrough \
  -destination "id=$UDID" -derivedDataPath "$DERIVED" CODE_SIGNING_ALLOWED=NO 2>&1 \
  | perl -MTime::HiRes=time -ne '
      BEGIN { $| = 1 }
      printf STDERR "%s", $_ if /error:|Test Case|TEST (SUCCEEDED|FAILED)/;
      printf "%.3f %s\n", time, $1 if /WALKTHROUGH-(\S.*)$/;' >"$MARKERS" || TEST_STATUS=$?

kill -INT "$RECORD_PID" 2>/dev/null || true
wait "$RECORD_PID" 2>/dev/null || true
RECORD_PID=""
[[ "$TEST_STATUS" -eq 0 ]] || die "The walkthrough test failed (status $TEST_STATUS); see output above."

echo "==> Editing the video"
# The recorder stores each frame's decode time seconds before its presentation time. When two
# frames share a presentation time, ffmpeg stops trusting presentation times and uses decode
# times for the rest of the file, so every later frame plays seconds early: captions trail their
# screens and the video ends on the Simulator's home screen. Matroska keeps only presentation
# times, so a stream copy into it keeps every frame at the time it was shown.
REC="$WORK/raw.mkv"
ffmpeg -y -loglevel error -i "$RAW" -c copy "$REC" || die "Could not copy the recording to $REC."
# Marker times become seconds into the recording.
awk -v start="$RECORD_START" '{ $1 = sprintf("%.3f", $1 - start); print }' "$MARKERS" >"$WORK/offsets.txt"
TOTAL="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$RAW")"

# Captions in step order; the last step's caption closes the video.
CAPTIONS=(
  "home|Home: choose Lite or Pro 2D"
  "assessment-options|Pro 2D Assessment: pick the camera angle"
  "assessment-analysis|Analyze a clip from your Photos library"
  "assessment-results|Phase frames, grades and coaching cues"
  "set-goal|Set Goal: choose a goal to work on"
  "history|History: every session is saved"
  "end|Only on iPhone: Record New, Set Goal live coaching and Lite analysis"
)
: >"$WORK/captions.txt"
for entry in "${CAPTIONS[@]}"; do echo "${entry#*|}" >>"$WORK/captions.txt"; done
mkdir -p "$WORK/captions"
swift "$REPO_ROOT/scripts/walkthrough_captions.swift" "$WORK/captions.txt" "$WORK/captions" 540 120 \
  || die "Could not render captions."

offset_of() { awk -v k="$1" '$2 == "STEP" && $3 == k {print $1}' "$WORK/offsets.txt"; }
analysis_start="$(awk '$2 == "ANALYSIS" && $3 == "start" {print $1}' "$WORK/offsets.txt")"
analysis_end="$(awk '$2 == "ANALYSIS" && $3 == "end" {print $1}' "$WORK/offsets.txt")"
[[ -n "$analysis_start" && -n "$analysis_end" ]] || die "Test never marked the analysis wait."

# Keep [0, cut_from] and [cut_to, end]; everything between is the analysis wait.
cut_from="$(awk -v a="$analysis_start" -v k="$ANALYSIS_KEEP_BEFORE" 'BEGIN{print a + k}')"
cut_to="$(awk -v a="$analysis_end" -v k="$ANALYSIS_KEEP_AFTER" 'BEGIN{print a - k}')"
removed="$(awk -v f="$cut_from" -v t="$cut_to" 'BEGIN{ d = t - f; print (d > 0 ? d : 0) }')"
# The recording starts on the Simulator's home screen while the test launches the app; the video
# starts just before the app's first screen.
lead="$(awk -v h="$(offset_of home)" 'BEGIN{ print (h > 0.3 ? h - 0.3 : 0) }')"
# Time in the edited video for a time in the recording.
shift_time() { awk -v t="$1" -v f="$cut_from" -v c="$cut_to" -v r="$removed" -v l="$lead" \
  'BEGIN{ if (t >= c) t = t - r; else if (t > f) t = f; print t - l }'; }

# The video ends 2.5 s after the closing step starts: the test's last pause. After that the test
# exits and the Simulator shows its home screen.
edited_total="$(shift_time "$(offset_of end)" | awk '{print $1 + 2.5}')"
INPUTS=(-i "$REC")
FILTER="[0:v]split=2[a][b];[a]trim=start=$lead:end=$cut_from,setpts=PTS-STARTPTS[v1];[b]trim=start=$cut_to,setpts=PTS-STARTPTS[v2];"
FILTER+="[v1][v2]concat=n=2:v=1:a=0,fps=24,scale=540:1174:flags=lanczos,pad=540:1294:0:0:0x122033[base];"
LABEL="base"
index=0
count=${#CAPTIONS[@]}
for entry in "${CAPTIONS[@]}"; do
  key="${entry%%|*}"
  begin_raw="$(offset_of "$key")"
  [[ -n "$begin_raw" ]] || die "Test never marked step '$key'."
  begin="$(shift_time "$begin_raw")"
  if (( index + 1 < count )); then
    next_key="${CAPTIONS[$((index + 1))]%%|*}"
    finish="$(shift_time "$(offset_of "$next_key")")"
  else
    finish="$edited_total"
  fi
  INPUTS+=(-loop 1 -framerate 24 -t "$edited_total" -i "$WORK/captions/caption-$index.png")
  FILTER+="[$LABEL][$((index + 1)):v]overlay=0:1174:enable='between(t,$begin,$finish)'[c$index];"
  LABEL="c$index"
  index=$((index + 1))
done
FILTER="${FILTER%;}"

# Raise the compression until the file fits under the size limit.
for crf in 26 30 34; do
  ffmpeg -y -loglevel error "${INPUTS[@]}" -filter_complex "$FILTER" -map "[$LABEL]" -an \
    -c:v libx264 -preset slow -crf "$crf" -pix_fmt yuv420p -movflags +faststart -t "$edited_total" "$OUT"
  size="$(stat -f %z "$OUT")"
  [[ "$size" -lt "$MAX_BYTES" ]] && break
done
[[ "$size" -lt "$MAX_BYTES" ]] || die "Video is $size bytes, over the $MAX_BYTES limit even at the highest compression."
echo "==> Wrote $OUT ($((size / 1000)) kB, $(printf '%.0f' "$edited_total") s)"

if [[ -n "$PR" ]]; then
  echo "==> Attaching the video to pull request #$PR"
  gh pr edit "$PR" --attach "$OUT"
fi
