from pathlib import Path

import cv2
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.models import BoundingBox, Detection, Keypoint
from app.services import goal_session_buffer
from app.services.object_detection import get_object_detection_model
from app.services.pose_model import get_pose_model
from conftest import IDLE_WRIST_Y, NECK_Y, PEAK_WRIST_Y, PELVIS_Y, kp

FPS = 30.0
GOAL_RULE_ID = "trophy_toss_arm_straight"


def _make_video(path: Path, num_frames: int) -> None:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, FPS, (64, 64))
    for i in range(num_frames):
        writer.write(np.full((64, 64, 3), i * 4 % 256, dtype=np.uint8))
    writer.release()


class ScriptedPoseModel:
    """Returns a scripted per-call wrist height (with a constant neck/pelvis), so a test can
    place a segment's accepted peak at a chosen sample index deterministically. A fresh instance
    is created per request via the dependency override, matching the process's real per-request
    lifecycle.

    `left_arm` optionally adds a constant left_shoulder/left_elbow/left_wrist triple every frame
    — needed to exercise a goal rule (e.g. trophy_toss_arm_straight) that reads those joints,
    without perturbing every existing test that doesn't care about them. "straight" is a ~180°
    (passing) arm angle; "bent" is a ~90° (failing, gte 145 threshold) arm angle.
    """

    _LEFT_ARM_GEOMETRY = {
        "straight": {"left_shoulder": (0.5, 0.3), "left_elbow": (0.5, 0.5), "left_wrist": (0.5, 0.7)},
        "bent": {"left_shoulder": (0.5, 0.3), "left_elbow": (0.5, 0.5), "left_wrist": (0.3, 0.5)},
    }

    def __init__(self, wrist_ys: list[float], left_arm: str | None = None):
        self._wrist_ys = wrist_ys
        self._i = 0
        self._left_arm = left_arm

    def infer(self, image, person_bbox=None):
        wrist_y = self._wrist_ys[self._i] if self._i < len(self._wrist_ys) else IDLE_WRIST_Y
        self._i += 1
        keypoints = {
            "neck": Keypoint(**kp(NECK_Y)),
            "pelvis": Keypoint(**kp(PELVIS_Y)),
            "right_wrist": Keypoint(**kp(wrist_y)),
        }
        if self._left_arm is not None:
            for joint, (x, y) in self._LEFT_ARM_GEOMETRY[self._left_arm].items():
                keypoints[joint] = Keypoint(**kp(y, x=x))
        return keypoints


class StubDetectionModel:
    def __init__(self, detections: list[Detection] | None = None):
        self._detections = detections or []

    def infer_with_person(self, image):
        return list(self._detections), [0.0, 0.0, 10.0, 10.0]


def _wrist_ys_with_single_peak(count: int, peak_index: int) -> list[float]:
    ys = [IDLE_WRIST_Y] * count
    ys[peak_index] = PEAK_WRIST_Y
    return ys


def _override(wrist_ys: list[float], left_arm: str | None = None, detections: list[Detection] | None = None):
    app.dependency_overrides[get_pose_model] = lambda: ScriptedPoseModel(wrist_ys, left_arm=left_arm)
    app.dependency_overrides[get_object_detection_model] = lambda: StubDetectionModel(detections)


@pytest.fixture(autouse=True)
def _reset_buffer():
    goal_session_buffer.clear_all()
    yield
    goal_session_buffer.clear_all()
    app.dependency_overrides.pop(get_pose_model, None)
    app.dependency_overrides.pop(get_object_detection_model, None)


@pytest.mark.asyncio
async def test_segment_confirmed_without_is_final_once_peak_clears_lag(tmp_path):
    # 30 samples spanning 2.9s (stride=3 @ 30fps), single accepted peak at sample 3 (t=0.3s) —
    # 2.6s behind the buffer's trailing edge, comfortably past CONFIRM_LAG_SECONDS (1.5s).
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s1&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=video_path.read_bytes(),
        )

    assert response.status_code == 200
    body = response.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["segment_index"] == 0
    assert isinstance(body["results"][0]["goal_result"]["passed"], bool)


@pytest.mark.asyncio
async def test_segment_within_lag_window_stays_provisional(tmp_path):
    # Peak at sample 28 (t=2.8s) of 30, only 0.1s behind the trailing edge (t=2.9s) — inside
    # CONFIRM_LAG_SECONDS, so not yet safe to score.
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=28))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s2&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=video_path.read_bytes(),
        )

    assert response.status_code == 200
    assert response.json() == {"results": []}  # present and empty, not omitted


@pytest.mark.asyncio
async def test_is_final_confirms_all_remaining_segments_regardless_of_lag(tmp_path):
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=28))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s3&goal_rule_id={GOAL_RULE_ID}&stride=3&is_final=true",
            content=video_path.read_bytes(),
        )

    assert response.status_code == 200
    body = response.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["segment_index"] == 0


@pytest.mark.asyncio
async def test_provisional_segment_confirmed_once_buffer_grows_past_lag_window(tmp_path):
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Chunk 1: peak at t=2.8s, buffer ends at t=2.9s -> not yet confirmed.
        _override(_wrist_ys_with_single_peak(count=30, peak_index=28))
        first = await client.post(
            f"/v1/goal/session/chunk?session_id=s4&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=video_path.read_bytes(),
        )
        assert first.json() == {"results": []}

        # Chunk 2: 20 idle samples continuing the buffer's clock (offset starts at 3.0s), pushing
        # the trailing edge to t=4.9s -> the first chunk's peak (t=2.8s) is now 2.1s old.
        idle_video_path = tmp_path / "idle.mp4"
        _make_video(idle_video_path, num_frames=60)
        _override([IDLE_WRIST_Y] * 20)
        second = await client.post(
            f"/v1/goal/session/chunk?session_id=s4&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=idle_video_path.read_bytes(),
        )

    assert second.status_code == 200
    body = second.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["segment_index"] == 0


@pytest.mark.asyncio
async def test_final_chunk_evicts_buffer_so_next_chunk_starts_fresh(tmp_path):
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        _override(_wrist_ys_with_single_peak(count=30, peak_index=3))
        final_response = await client.post(
            f"/v1/goal/session/chunk?session_id=s5&goal_rule_id={GOAL_RULE_ID}&stride=3&is_final=true",
            content=video_path.read_bytes(),
        )
        assert final_response.json()["results"][0]["segment_index"] == 0

        # A follow-up chunk under the same session_id after eviction must start a fresh buffer:
        # if reported_count/offset had leaked, this segment would come back as index 1 (or be
        # skipped), not index 0 again.
        _override(_wrist_ys_with_single_peak(count=30, peak_index=3))
        followup = await client.post(
            f"/v1/goal/session/chunk?session_id=s5&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=video_path.read_bytes(),
        )

    assert followup.status_code == 200
    body = followup.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["segment_index"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_goal", ["not_a_real_rule", "behind_server_contact_shoulder_angle"])
async def test_unknown_or_other_view_goal_rule_id_returns_400_and_leaves_buffer_untouched(tmp_path, bad_goal):
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        bad = await client.post(
            f"/v1/goal/session/chunk?session_id=s6&goal_rule_id={bad_goal}&stride=3",
            content=video_path.read_bytes(),
        )
        assert bad.status_code == 400

        # If the failed call had appended anything, this otherwise-identical fresh-buffer
        # scenario would no longer resolve to segment_index 0 confirmed on its own.
        _override(_wrist_ys_with_single_peak(count=30, peak_index=3))
        valid = await client.post(
            f"/v1/goal/session/chunk?session_id=s6&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=video_path.read_bytes(),
        )

    assert valid.status_code == 200
    body = valid.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["segment_index"] == 0


@pytest.mark.asyncio
async def test_phase_frame_and_cue_populated_for_non_contact_goal_phase_on_a_miss(tmp_path):
    # GOAL_RULE_ID ("trophy_toss_arm_straight") targets trophy_pose, not contact — proves the
    # frame follows the goal's own phase rather than being hardcoded to contact. A constant
    # "bent" left arm fails the rule's gte-145 threshold on every candidate trophy frame.
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3), left_arm="bent")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s7&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=video_path.read_bytes(),
        )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["goal_result"]["passed"] is False
    assert result["goal_result"]["phase"] == "trophy_pose"
    assert result["goal_result"]["cue"] is not None
    assert result["goal_result"]["cue"]["rule_id"] == GOAL_RULE_ID
    assert result["phase_frame"] is not None
    assert "left_shoulder" in result["phase_frame"]["frame"]["keypoints"]
    assert isinstance(result["phase_frame"]["frame"]["timestamp"], float)


@pytest.mark.asyncio
async def test_phase_frame_present_and_cue_none_on_a_pass(tmp_path):
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3), left_arm="straight")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s8&goal_rule_id={GOAL_RULE_ID}&stride=3",
            content=video_path.read_bytes(),
        )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["goal_result"]["passed"] is True
    assert result["goal_result"]["phase"] == "trophy_pose"
    assert result["goal_result"]["cue"] is None
    assert result["phase_frame"] is not None


@pytest.mark.asyncio
async def test_phase_frame_none_when_goal_phase_never_detected(tmp_path):
    # No left-arm keypoints at all and no pelvis-derived hip signal that would let trophy_pose
    # resolve deterministically is hard to construct without a detectable trophy frame — instead
    # this drives racket_drop_ball_height (phase=racket_drop), whose search window is strictly
    # between trophy_idx and contact_idx; with a single sharp wrist peak (contact immediately
    # follows trophy with no frames between), that window is empty and racket_drop is never
    # detected, response otherwise unchanged (goal_result still present, phase still populated).
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/v1/goal/session/chunk?session_id=s9&goal_rule_id=racket_drop_ball_height&stride=3",
            content=video_path.read_bytes(),
        )

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["phase_frame"] is None
    assert result["goal_result"]["phase"] == "racket_drop"
    # MYS-80: a goal whose phase was never found is not met.
    assert result["goal_result"]["passed"] is False
    assert result["goal_result"]["measured"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "goal,view,status",
    [
        ("behind_server_racket_drop_ball_left_right", "behind_server", 200),
        ("trophy_toss_arm_straight", "behind_server", 400),
        ("behind_server_racket_drop_ball_left_right", "open_side", 400),
    ],
)
async def test_chunk_view_selects_which_angles_goals_are_accepted(tmp_path, goal, view, status):
    # P7e: the angle travels with each chunk, and a goal of the other angle's rule set is refused.
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s9&goal_rule_id={goal}&stride=3&is_final=true&view={view}",
            content=video_path.read_bytes(),
        )

    assert response.status_code == status
    if status == 200:
        result = response.json()["results"][0]["goal_result"]
        assert result["phase"] == "racket_drop"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "goal,view,status",
    [
        ("trophy_toss_arm_straight", "open_side", 200),
        ("behind_server_racket_drop_racket_depth", "behind_server", 200),
        ("racket_drop_ball_height", "open_side", 400),
        ("release_toss_hand_eye_height", "open_side", 400),
        ("behind_server_racket_drop_ball_height", "behind_server", 400),
    ],
)
async def test_chunk_swing_refuses_goals_that_need_the_ball(tmp_path, goal, view, status):
    # P7j: a shadow swing has no ball, so a goal that reads the ball or release is refused.
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s10&goal_rule_id={goal}&stride=3&is_final=true&view={view}&swing=shadow",
            content=video_path.read_bytes(),
        )

    assert response.status_code == status


@pytest.mark.asyncio
async def test_shadow_chunk_phase_frame_draws_no_ball_box(tmp_path):
    # P7j: a shadow swing's goal frame shows no ball box, even when the detector finds one (a ball
    # held in the hand or lying in the room); the racket box stays.
    box = BoundingBox(x_min=0.4, y_min=0.4, x_max=0.45, y_max=0.45)
    seen = [Detection(label="ball", confidence=0.8, bbox=box), Detection(label="racket", confidence=0.8, bbox=box)]
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        labels = {}
        for swing in ("court", "shadow"):
            _override(_wrist_ys_with_single_peak(count=30, peak_index=3), left_arm="straight", detections=seen)
            response = await client.post(
                f"/v1/goal/session/chunk?session_id=s11-{swing}&goal_rule_id={GOAL_RULE_ID}&stride=3&is_final=true&swing={swing}",
                content=video_path.read_bytes(),
            )
            labels[swing] = {d["label"] for d in response.json()["results"][0]["phase_frame"]["detections"]}

    assert labels == {"court": {"ball", "racket"}, "shadow": {"racket"}}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query,status",
    [
        ("goal_rule_id=move_like_start_to_trophy_pose&pro_id=carlos_alcaraz&swing=shadow", 200),
        ("goal_rule_id=move_like_trophy_pose_to_contact&pro_id=carlos_alcaraz&swing=shadow", 400),
        ("goal_rule_id=move_like_trophy_pose_to_contact&pro_id=carlos_alcaraz&swing=shadow&racket=true", 200),
        ("goal_rule_id=move_like_trophy_pose_to_contact&pro_id=carlos_alcaraz", 200),
        ("goal_rule_id=move_like_start_to_trophy_pose", 400),
        ("goal_rule_id=move_like_start_to_trophy_pose&pro_id=novak_djokovic", 400),
    ],
)
async def test_chunk_accepts_a_move_like_goal_only_where_the_pro_and_racket_allow_it(tmp_path, query, status):
    # P7i part 6c: a movement goal needs a pro whose profile holds the stretch, and a shadow swing
    # reaches contact only with a racket in hand (MYS-88).
    video_path = tmp_path / "clip.mp4"
    _make_video(video_path, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=3))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/v1/goal/session/chunk?session_id=s11&{query}&stride=3&is_final=true&view=behind_server",
            content=video_path.read_bytes(),
        )

    assert response.status_code == status
