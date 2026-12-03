"""P7b: behind-server camera angle.

Real keypoints (tests/fixtures/behind_server/*.json.gz) come from the 11 clips filmed from
behind the server, run through the project's own RTMPose model with tools/left_right_check.py.
Source: the captain's ask to start P7b with the left/right check on all 11 clips, and the P7b
roadmap section (view threaded per session, behind-server rules alongside the open-side ones).
"""

import functools
import gzip
import json
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.engine.angles import MIN_CONFIDENCE
from app.engine.context import ServeContext
from app.engine.phases import detect_phases, segment_serves, segment_serves_with_peaks, slice_detections_by_segments
from app.engine.rules import RULES_BY_ID, compute_metric_value, evaluate_rules
from app.main import app
from app.models import Detection, Frame, ServePhase
from tools.left_right_check import check_left_right, load_fixture
from tools.phase_score import BEHIND_RELEASE_TOLERANCE

FIXTURES = Path(__file__).parent / "fixtures" / "behind_server"
DETECTIONS = Path(__file__).parent / "fixtures" / "behind_server_detections"
PHASE_LABELS = Path(__file__).parent.parent / "tools" / "behind_server_phase_labels.json"
COUNT_GROUND_TRUTH = Path(__file__).parent.parent / "tools" / "segmentation_count_ground_truth.json"


@functools.cache
def _clips() -> dict[str, list[Frame]]:
    return {p.name.removesuffix(".json.gz"): load_fixture(p) for p in sorted(FIXTURES.glob("*.json.gz"))}


@functools.cache
def _detections(stem: str) -> list[list[Detection]]:
    # Boxes from the project's generic YOLO model, aligned frame for frame with the keypoint
    # fixture of the same name: what /v1/analyze receives in production. Regenerate both with
    # tools/left_right_check.py --write-fixtures ... --write-detections ... (same stride-2 sampling).
    with gzip.open(DETECTIONS / f"{stem}.json.gz", "rt") as f:
        return [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]


def _label_tolerances() -> dict[str, float]:
    return json.loads(PHASE_LABELS.read_text())["tolerances"]


def _phase_labels() -> list[tuple[str, int, dict[str, float]]]:
    videos = json.loads(PHASE_LABELS.read_text())["videos"]
    return [(stem, s["serve_index"], s["phases"]) for stem, serves in videos.items() for s in serves]


def _expected_counts() -> list[tuple[str, int, bool]]:
    videos = json.loads(COUNT_GROUND_TRUTH.read_text())["videos"]
    return [
        (Path(name).stem, entry["expected_count"], entry.get("blocking", True))
        for name, entry in videos.items()
        if name.startswith("behind_server/")
    ]


def test_every_behind_server_clip_has_a_fixture_and_a_ground_truth_count():
    assert sorted(stem for stem, _, _ in _expected_counts()) == sorted(_clips())
    assert len(_clips()) == 11


@pytest.mark.parametrize("stem,expected,blocking", _expected_counts())
def test_serve_count_from_behind_matches_ground_truth(stem, expected, blocking):
    counted = len(segment_serves(_clips()[stem], context=ServeContext(view="behind_server")))
    if blocking:
        assert counted == expected
    else:
        # The shadow-swing clip contains ball-less swings that are pose-indistinguishable from
        # serves; it is documented as non-blocking, so only require it finds the real ones.
        assert counted >= expected


# Hand labels came from the real clips (tools/behind_server_phase_labels.json) and carry their own
# tolerances; release is widened to BEHIND_RELEASE_TOLERANCE (see tools/phase_score.py).
_LABELED_SERVES = [pytest.param(*row, id=f"{row[0][-24:]}-{row[1]}") for row in _phase_labels()]


def _detected_phases(stem: str, serve_index: int):
    context = ServeContext(view="behind_server")
    segments = segment_serves(_clips()[stem], context=context)
    detections = slice_detections_by_segments(_detections(stem), segments)[serve_index - 1]
    return segments[serve_index - 1], detect_phases(segments[serve_index - 1], detections, context=context)


@pytest.mark.parametrize("stem,serve_index,labels", _LABELED_SERVES)
def test_behind_server_phases_land_on_hand_labeled_moments(stem, serve_index, labels):
    _, phases = _detected_phases(stem, serve_index)
    for name, tolerance in {**_label_tolerances(), "release": BEHIND_RELEASE_TOLERANCE}.items():
        frame = next(f for key, f in phases.items() if key.value == name)
        assert frame is not None, name
        assert frame.timestamp == pytest.approx(labels[name], abs=tolerance), name


TOSS_SPAN_RULE = "behind_server_racket_drop_ball_left_right"


def _fired_ids(frames, detections) -> set[str]:
    return {d.rule_id for d in evaluate_rules(frames, detections, view="behind_server")}


@pytest.mark.parametrize("stem,serve_index,labels", _LABELED_SERVES)
def test_behind_server_rules_pass_on_the_hand_labeled_frames_of_good_serves(stem, serve_index, labels):
    # The footage is one player's good serves, so every behind-server rule except toss left/right
    # must stay clean on the frame a person marked as that phase: the thresholds sit outside what
    # good serves measure. Toss left/right is the captain's literal nose-to-hitting-shoulder span
    # and fires on many good serves by their choice. Ball boxes go in so the toss rules read the
    # ball the engine picks (serve 3 of the four-serve clip used to read a faint box 0.06 above
    # the shoulder).
    context = ServeContext(view="behind_server")
    segments = segment_serves(_clips()[stem], context=context)
    segment = segments[serve_index - 1]
    segment_dets = slice_detections_by_segments(_detections(stem), segments)[serve_index - 1]
    labeled = {
        ServePhase(name): min(range(len(segment)), key=lambda i: abs(segment[i].timestamp - labels[name]))
        for name in ("release", "trophy_pose", "racket_drop", "contact")
    }
    frames = {phase: segment[i] for phase, i in labeled.items()}
    detections = {phase: segment_dets[i] for phase, i in labeled.items()}
    assert _fired_ids(frames, detections) <= {TOSS_SPAN_RULE}


@pytest.mark.parametrize("stem,serve_index,labels", _LABELED_SERVES)
def test_behind_server_rules_pass_on_the_frames_the_engine_picks_for_good_serves(stem, serve_index, labels):
    # Set Goal and Assessment score the frames detect_phases picks, which can sit up to 0.13 s
    # from the hand-labeled ones, so every rule except toss left/right must stay clean there too.
    context = ServeContext(view="behind_server")
    segments = segment_serves(_clips()[stem], context=context)
    segment = segments[serve_index - 1]
    segment_dets = slice_detections_by_segments(_detections(stem), segments)[serve_index - 1]
    picked = detect_phases(segment, segment_dets, context)
    frames = {phase: frame for phase, frame in picked.items() if frame is not None}
    detections = {phase: segment_dets[segment.index(frame)] for phase, frame in frames.items()}
    assert set(frames) >= {ServePhase.trophy_pose, ServePhase.racket_drop, ServePhase.contact}
    assert _fired_ids(frames, detections) <= {TOSS_SPAN_RULE}


def test_toss_between_nose_and_hitting_shoulder_flags_most_of_the_good_serves_as_the_captain_chose():
    # Source: the captain's P7e answer, "nose to hitting shoulder, plus a small margin", taken
    # knowing the good serves toss past the hitting shoulder (0.143 past at most). This pins the
    # cost: 13 of the 18 labeled racket drops fire, and no other behind-server rule ever does.
    fired = 0
    for stem, serve_index, labels in _phase_labels():
        segments = segment_serves(_clips()[stem], context=ServeContext(view="behind_server"))
        segment = segments[serve_index - 1]
        segment_dets = slice_detections_by_segments(_detections(stem), segments)[serve_index - 1]
        i = min(range(len(segment)), key=lambda k: abs(segment[k].timestamp - labels["racket_drop"]))
        fired += TOSS_SPAN_RULE in _fired_ids({ServePhase.racket_drop: segment[i]}, {ServePhase.racket_drop: segment_dets[i]})
    assert fired == 13


@pytest.mark.parametrize("stem", sorted(_clips()))
def test_serve_count_does_not_depend_on_the_view_so_set_goal_counts_from_behind_stay_the_baseline(stem):
    # P7e gate: Set Goal counts from behind match the P7d baseline. segment_serves_with_peaks reads
    # only the hitting side from the context, so the view added to the chunk endpoint cannot move
    # a count; the behind-server count tests above pin the counts themselves.
    frames = _clips()[stem]
    behind = segment_serves_with_peaks(frames, context=ServeContext(view="behind_server"))
    open_side = segment_serves_with_peaks(frames, context=ServeContext(view="open_side"))
    assert [peak for _, peak in behind] == [peak for _, peak in open_side]


@pytest.mark.parametrize("stem,serve_index,labels", _LABELED_SERVES)
def test_behind_server_racket_is_found_low_at_racket_drop_on_every_labeled_serve(stem, serve_index, labels):
    # Racket-drop depth goal: the racket's lowest edge relative to the hitting shoulder, read
    # from the racket box at the labeled racket drop (-0.058 to 0.005 on the 18 good serves).
    context = ServeContext(view="behind_server")
    segments = segment_serves(_clips()[stem], context=context)
    segment = segments[serve_index - 1]
    segment_dets = slice_detections_by_segments(_detections(stem), segments)[serve_index - 1]
    i = min(range(len(segment)), key=lambda k: abs(segment[k].timestamp - labels["racket_drop"]))
    depth = compute_metric_value(segment[i], "racket_low_offset_y", ["right_shoulder"], segment_dets[i])
    assert depth is not None and depth < RULES_BY_ID["behind_server_racket_drop_racket_depth"].threshold


@pytest.mark.parametrize("stem,serve_index,labels", _LABELED_SERVES)
def test_behind_server_toss_is_read_above_the_shoulder_at_racket_drop_on_every_labeled_serve(stem, serve_index, labels):
    # Step zero of P7e: the toss-ball pick must find the real ball on all 18 labeled serves.
    context = ServeContext(view="behind_server")
    segments = segment_serves(_clips()[stem], context=context)
    segment = segments[serve_index - 1]
    segment_dets = slice_detections_by_segments(_detections(stem), segments)[serve_index - 1]
    i = min(range(len(segment)), key=lambda k: abs(segment[k].timestamp - labels["racket_drop"]))
    height = compute_metric_value(segment[i], "ball_offset_y", ["left_shoulder"], segment_dets[i])
    assert height is not None and 0.2 < height < 0.45


@pytest.mark.parametrize("stem", sorted(_clips()))
def test_pose_model_keeps_left_and_right_straight_from_behind(stem):
    result = check_left_right(_clips()[stem])
    assert result.passed, result


def _swap_sides_from(frames: list[Frame], start: int) -> list[Frame]:
    swapped = []
    for i, frame in enumerate(frames):
        keypoints = dict(frame.keypoints)
        if i >= start:
            for name, kp in frame.keypoints.items():
                if name.startswith("left_"):
                    keypoints[name] = frame.keypoints.get("right_" + name[5:], kp)
                elif name.startswith("right_"):
                    keypoints[name] = frame.keypoints.get("left_" + name[6:], kp)
        swapped.append(frame.model_copy(update={"keypoints": keypoints}))
    return swapped


def test_left_right_check_fails_when_the_model_swaps_sides_mid_clip():
    frames = _clips()["behind_right_flat_2serve_30fps_720x1280_galdi_holdout"]
    assert check_left_right(frames).passed

    result = check_left_right(_swap_sides_from(frames, start=len(frames) // 2))
    assert not result.passed
    assert result.flip_frames >= 1


def test_left_right_check_fails_when_hitting_wrist_peaks_before_toss_wrist():
    frames = _clips()["behind_right_flat_3serve_30fps_720x1280_galdi"]
    result = check_left_right(_swap_sides_from(frames, start=0))
    assert any(lead < 0 for lead in result.toss_leads)
    assert not result.passed


def _first_serve_payload() -> dict:
    frames = _clips()["behind_right_flat_1serve_30fps_720x1280_galdi"]
    return {"frames": [f.model_dump() for f in frames]}


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
async def test_analyze_with_behind_server_view_runs_the_behind_server_rule_set(client):
    # From behind, the open-side contact_shoulders_stacked rule reads shoulder width in the
    # image, so it fires on every serve; the behind-server set has no such rule.
    response = await client.post("/v1/analyze", json={**_first_serve_payload(), "view": "behind_server"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["phases"]) == 6
    assert body["cues"] == []
    assert body["summary"] is not None


@pytest.mark.asyncio
async def test_analyze_behind_server_flags_a_collapsed_hip_at_contact(client):
    # Guards the empty-cues assertion above, which would also pass if the view filter dropped
    # every rule: swing the knee of a real serve out sideways at its contact frame and the
    # behind-server hip rule must fire. The detector reads the toss-side knee only to place the
    # finish, in frames after contact, so editing the contact frame leaves every phase in place.
    payload = _first_serve_payload()
    request = {**payload, "view": "behind_server"}
    baseline = (await client.post("/v1/analyze", json=request)).json()
    contact = next(p for p in baseline["phases"] if p["phase"] == "contact")
    hip = payload["frames"][contact["frame_index"]]["keypoints"]["left_hip"]
    assert hip["confidence"] >= MIN_CONFIDENCE
    payload["frames"][contact["frame_index"]]["keypoints"]["left_knee"] = {
        "x": hip["x"] + 0.2,
        "y": hip["y"],
        "confidence": 0.95,
    }

    response = (await client.post("/v1/analyze", json=request)).json()

    assert response["phases"] == baseline["phases"]
    cues = {c["rule_id"]: c for c in response["cues"]}
    assert cues["behind_server_contact_left_hip_angle"]["measured_value"] < 120
    assert all(RULES_BY_ID[rule_id].view == "behind_server" for rule_id in cues)


@pytest.mark.asyncio
async def test_analyze_without_view_still_uses_open_side_rules(client):
    response = await client.post("/v1/analyze", json=_first_serve_payload())
    assert response.status_code == 200
    assert [c["rule_id"] for c in response.json()["cues"]] == ["contact_shoulders_stacked"]


@pytest.mark.asyncio
async def test_analyze_rejects_an_unknown_view(client):
    response = await client.post("/v1/analyze", json={**_first_serve_payload(), "view": "overhead"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_analyze_rejects_a_goal_rule_from_the_other_view(client):
    # An open-side goal rule never fires from behind, which would read as a pass.
    response = await client.post(
        "/v1/analyze",
        json={**_first_serve_payload(), "view": "behind_server", "goal_rule_id": "trophy_toss_arm_straight"},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_segment_endpoint_accepts_the_view(client):
    frames = _clips()["behind_right_flat_2serve_30fps_720x1280_galdi_holdout"]
    response = await client.post(
        "/v1/segment", json={"frames": [f.model_dump() for f in frames], "view": "behind_server"}
    )
    assert response.status_code == 200
    assert len(response.json()["segments"]) == 2


def test_behind_server_rule_set_is_independent_of_the_open_side_set():
    from app.engine.rules import _RULES

    by_view: dict[str, list] = {}
    for rule in _RULES:
        by_view.setdefault(rule.view, []).append(rule)
    assert set(by_view) == {"open_side", "behind_server"}
    # The open-side nine are untouched; behind-server rules carry their own ids so each view's
    # thresholds stay independently calibratable.
    assert len(by_view["open_side"]) == 9
    assert not {r.id for r in by_view["open_side"]} & {r.id for r in by_view["behind_server"]}
