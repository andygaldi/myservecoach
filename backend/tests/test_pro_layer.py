"""P7i part 3: the engine pro layer.

Intent: the approved P7i plan and the task's words. ServeContext.pro; an optional pro_id on
/v1/analyze and /v1/goal/session/chunk; an unknown pro, or one with no profile for the view, is a
400 like the goal view check; the response gains pro_comparison per checkpoint (rule id, phase,
measured value, pro target, match and close bands, grade, direction), passing checkpoints
included; without pro_id every response is unchanged; a shadow swing keeps skipping the checks that
read the ball or release with a pro picked.

Fixtures are the committed held-out pro serves (keypoints and detections from real footage), sent
through the engine, so the phases and readings are the engine's own.
"""

import copy
import functools
import gzip
import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.engine import pros
from app.engine.context import ServeContext
from app.engine.rules import RULES_BY_ID
from app.engine.scoring import score_segment
from app.main import app
from app.engine.phases import detect_phases
from app.models import Detection, Keypoint, ServePhase
from app.services import goal_session_buffer
from app.services.object_detection import get_object_detection_model
from app.services.pose_model import get_pose_model
from tools.left_right_check import load_fixture
from conftest import IDLE_WRIST_Y, NECK_Y, PEAK_WRIST_Y, PELVIS_Y, kp

FIXTURES = Path(__file__).parent / "fixtures"
ALCARAZ_SERVE = "alcaraz_behind_iw26_02595"
SHELTON_SERVE = "shelton_behind_dec25_04642"
# A Shelton serve with a detected toss ball: fires the eye-height and ball left-right cues.
SHELTON_BALL_SERVE = "shelton_behind_dec25_00296"
BEHIND_CHECKPOINTS = [
    "behind_server_release_toss_arm_straight",
    "behind_server_release_toss_hand_eye_height",
    "behind_server_trophy_toss_arm_straight",
    "behind_server_trophy_toss_arm_vertical",
    "behind_server_trophy_hitting_elbow_torso",
    "behind_server_contact_shoulder_angle",
    # behind_server_contact_left_hip_angle is switched off (P7n part 1): the profile keeps its
    # numbers, the comparison leaves the row out.
]


@functools.cache
def _serve(serve_id: str) -> tuple[list, list]:
    frames = load_fixture(FIXTURES / "pro_serves" / f"{serve_id}.json.gz")
    with gzip.open(FIXTURES / "pro_serves_detections" / f"{serve_id}.json.gz", "rt") as f:
        detections = [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]
    return frames, detections


def _request_body(serve_id: str, **extra) -> dict:
    frames, detections = _serve(serve_id)
    return {
        "frames": [f.model_dump() for f in frames],
        "detections": [[d.model_dump() for d in dets] for dets in detections],
        "view": "behind_server",
        **extra,
    }


async def _analyze(body: dict):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/v1/analyze", json=body)


@pytest.mark.asyncio
async def test_a_pro_adds_one_row_per_included_checkpoint_passing_ones_too():
    response = await _analyze(_request_body(ALCARAZ_SERVE, pro_id="carlos_alcaraz"))

    assert response.status_code == 200
    body = response.json()
    comparison = body["pro_comparison"]
    assert (comparison["pro_id"], comparison["name"]) == ("carlos_alcaraz", "Carlos Alcaraz")
    assert [c["rule_id"] for c in comparison["checkpoints"]] == BEHIND_CHECKPOINTS
    # This serve fires no cue under today's rules, yet every checkpoint is still reported.
    assert body["cues"] == []


@pytest.mark.asyncio
async def test_a_row_carries_the_reading_the_target_the_bands_the_grade_and_the_direction():
    body = (await _analyze(_request_body(ALCARAZ_SERVE, pro_id="carlos_alcaraz"))).json()
    rows = {c["rule_id"]: c for c in body["pro_comparison"]["checkpoints"]}

    arm = rows["behind_server_trophy_toss_arm_straight"]
    assert arm["phase"] == "trophy_pose"
    assert arm["metric"] == "angle"
    assert arm["measured_value"] == pytest.approx(172.18, abs=0.01)
    assert arm["target"] == 170.0813
    assert arm["match_band"] == [163.9687, 176.194]
    assert arm["close_band"] == [157.856, 180.0]
    assert arm["grade"] == "match"
    assert arm["gap"] == pytest.approx(2.10, abs=0.01)
    assert arm["direction"] == "within"
    # Distances are in torso lengths: the eye-height rule scores y_diff_torso.
    assert rows["behind_server_release_toss_hand_eye_height"]["metric"] == "y_diff_torso"
    assert rows["behind_server_release_toss_hand_eye_height"]["measured_value"] == pytest.approx(-0.366, abs=0.001)
    # A close reading below the match band: elbow to torso at trophy pose sits under 1.94.
    elbow = rows["behind_server_trophy_hitting_elbow_torso"]
    assert (elbow["grade"], elbow["direction"]) == ("close", "below")


@pytest.mark.asyncio
async def test_the_same_serve_grades_differently_against_the_other_pro():
    shelton = (await _analyze(_request_body(SHELTON_SERVE, pro_id="ben_shelton"))).json()
    alcaraz = (await _analyze(_request_body(SHELTON_SERVE, pro_id="carlos_alcaraz"))).json()

    def grades(body):
        return {c["rule_id"]: c["grade"] for c in body["pro_comparison"]["checkpoints"]}

    assert shelton["pro_comparison"]["name"] == "Ben Shelton"
    assert grades(shelton)["behind_server_trophy_hitting_elbow_torso"] == "match"
    assert grades(alcaraz)["behind_server_trophy_hitting_elbow_torso"] == "close"
    assert grades(shelton) != grades(alcaraz)


@pytest.mark.asyncio
async def test_without_a_pro_the_response_has_exactly_the_fields_it_had_before():
    body = (await _analyze(_request_body(ALCARAZ_SERVE))).json()

    assert set(body) == {"cues", "summary", "phases", "goal_result"}


@pytest.mark.asyncio
async def test_a_pro_changes_no_cue_and_no_phase_and_no_goal_it_has_no_target_for():
    # The racket-depth rule is in no profile, so the goal scores as Standard. Goals a profile does
    # cover are P7i part 5's (tests/test_set_goal_pro.py).
    goal = "behind_server_racket_drop_racket_depth"
    plain = (await _analyze(_request_body(SHELTON_BALL_SERVE, goal_rule_id=goal))).json()
    with_pro = (await _analyze(_request_body(SHELTON_BALL_SERVE, goal_rule_id=goal, pro_id="carlos_alcaraz"))).json()

    assert plain["cues"], "the fixture serve must fire a cue for this to compare anything"
    with_pro.pop("pro_comparison")
    assert with_pro == plain


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "extra",
    [
        {"pro_id": "roger_federer"},
        {"pro_id": ""},
        {"pro_id": "carlos_alcaraz", "view": "open_side"},  # no open-side profile exists yet
    ],
)
async def test_an_unknown_pro_or_one_with_no_profile_for_the_view_is_a_400(extra):
    body = _request_body(ALCARAZ_SERVE)
    body.update(extra)

    response = await _analyze(body)

    assert response.status_code == 400
    assert "pro_id" in response.json()["detail"]


@pytest.mark.asyncio
async def test_a_pro_id_that_is_a_path_is_just_unknown():
    response = await _analyze(_request_body(ALCARAZ_SERVE, pro_id="../rules"))

    assert response.status_code == 400


def test_a_shadow_swing_with_a_pro_still_skips_the_release_checks():
    frames, detections = _serve(ALCARAZ_SERVE)

    scored = score_segment(frames, detections, context=ServeContext(view="behind_server", swing="shadow", pro="carlos_alcaraz"))

    assert [c.rule_id for c in scored.pro_comparison.checkpoints] == BEHIND_CHECKPOINTS[2:]
    assert all(c.phase.value != "release" for c in scored.pro_comparison.checkpoints)


def _shelton_profile_with_ball_checkpoints(monkeypatch) -> list[str]:
    profile = copy.deepcopy(pros.PROFILES["ben_shelton"])
    ball_rules = [r.id for r in RULES_BY_ID.values() if r.view == "behind_server" and r.metric.startswith("ball")]
    assert ball_rules
    for rule_id in ball_rules:
        profile["views"]["behind_server"]["rules"][rule_id] = {
            "phase": RULES_BY_ID[rule_id].phase.value, "metric": RULES_BY_ID[rule_id].metric, "n": 7,
            "median": 0.0, "spread": 1.0, "error": 1.0, "match_band": [-9.0, 9.0], "close_band": [-19.0, 19.0],
            "included": True,
        }
    monkeypatch.setitem(pros.PROFILES, "ben_shelton", profile)
    return ball_rules


def test_a_shadow_swing_with_a_pro_shows_no_ball_checkpoint_end_to_end(monkeypatch):
    # Proves the end-to-end behavior only: score_segment already strips ball boxes in a shadow
    # swing, so this cannot fail from the comparison's own filter (the next test covers that).
    ball_rules = _shelton_profile_with_ball_checkpoints(monkeypatch)
    frames, detections = _serve(SHELTON_BALL_SERVE)

    court = score_segment(frames, detections, context=ServeContext(view="behind_server", pro="ben_shelton"))
    shadow = score_segment(frames, detections, context=ServeContext(view="behind_server", swing="shadow", pro="ben_shelton"))

    assert set(ball_rules) <= {c.rule_id for c in court.pro_comparison.checkpoints}
    assert not set(ball_rules) & {c.rule_id for c in shadow.pro_comparison.checkpoints}


def test_the_comparison_itself_skips_what_a_shadow_swing_cannot_read(monkeypatch):
    # score_segment already blanks release and the ball in a shadow swing; the comparison must not
    # depend on that, so it is called here with the unblanked phases and ball boxes of a real serve,
    # against a profile that includes the ball checkpoints.
    ball_rules = _shelton_profile_with_ball_checkpoints(monkeypatch)
    frames, detections = _serve(SHELTON_BALL_SERVE)
    phase_frames = detect_phases(frames, detections, ServeContext(view="behind_server"))
    assert phase_frames[ServePhase.release] is not None
    by_id = {id(f): d for f, d in zip(frames, detections)}
    phase_detections = {p: by_id[id(f)] for p, f in phase_frames.items() if f is not None}

    court = pros.compare_to_pro(phase_frames, phase_detections, ServeContext(view="behind_server", pro="ben_shelton"))
    shadow = pros.compare_to_pro(phase_frames, phase_detections,
                                 ServeContext(view="behind_server", swing="shadow", pro="ben_shelton"))

    assert set(ball_rules) <= {c.rule_id for c in court.checkpoints}
    assert [c.rule_id for c in shadow.checkpoints] == BEHIND_CHECKPOINTS[2:]


def test_a_checkpoint_the_profile_leaves_out_is_not_compared(monkeypatch):
    profile = copy.deepcopy(pros.PROFILES["ben_shelton"])
    profile["views"]["behind_server"]["rules"]["behind_server_contact_shoulder_angle"]["included"] = False
    monkeypatch.setitem(pros.PROFILES, "ben_shelton", profile)
    frames, detections = _serve(SHELTON_SERVE)

    scored = score_segment(frames, detections, context=ServeContext(view="behind_server", pro="ben_shelton"))

    assert "behind_server_contact_shoulder_angle" not in [c.rule_id for c in scored.pro_comparison.checkpoints]
    assert len(scored.pro_comparison.checkpoints) == 5


def test_the_committed_profiles_ride_rules_json_without_copying_it():
    assert {"carlos_alcaraz", "ben_shelton"} <= set(pros.PROFILES)
    for profile in pros.PROFILES.values():
        for view, data in profile["views"].items():
            for rule_id, entry in data["rules"].items():
                rule = RULES_BY_ID[rule_id]
                assert (rule.view, rule.phase.value, rule.metric) == (view, entry["phase"], entry["metric"])


class _ScriptedPose:
    """One accepted wrist peak at sample 3 and a straight tossing arm, enough for the chunk
    endpoint to find one serve segment; the pro layer itself is exercised on real serves above."""

    def __init__(self):
        self._i = 0

    def infer(self, image, person_bbox=None):
        wrist_y = PEAK_WRIST_Y if self._i == 3 else IDLE_WRIST_Y
        self._i += 1
        return {
            "neck": Keypoint(**kp(NECK_Y)),
            "pelvis": Keypoint(**kp(PELVIS_Y)),
            "right_wrist": Keypoint(**kp(wrist_y)),
            "left_shoulder": Keypoint(**kp(0.3, x=0.5)),
            "left_elbow": Keypoint(**kp(0.5, x=0.5)),
            "left_wrist": Keypoint(**kp(0.7, x=0.5)),
        }


class _NoDetections:
    def infer_with_person(self, image):
        return [], [0.0, 0.0, 10.0, 10.0]


def _write_video(path: Path, num_frames: int = 90) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (64, 64))
    for i in range(num_frames):
        writer.write(np.full((64, 64, 3), i * 4 % 256, dtype=np.uint8))
    writer.release()


@pytest.fixture
def _reset_chunk_state():
    goal_session_buffer.clear_all()
    yield
    goal_session_buffer.clear_all()
    app.dependency_overrides.pop(get_pose_model, None)
    app.dependency_overrides.pop(get_object_detection_model, None)


async def _chunk(tmp_path, query: str):
    video = tmp_path / "clip.mp4"
    _write_video(video)
    app.dependency_overrides[get_pose_model] = lambda: _ScriptedPose()
    app.dependency_overrides[get_object_detection_model] = lambda: _NoDetections()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post(
            f"/v1/goal/session/chunk?session_id=s&stride=3&is_final=true&{query}", content=video.read_bytes())


@pytest.mark.asyncio
@pytest.mark.parametrize("pro", ["roger_federer", "carlos_alcaraz"])
async def test_a_chunk_with_an_unknown_pro_or_none_for_the_view_is_a_400(tmp_path, _reset_chunk_state, pro):
    # carlos_alcaraz has no open-side profile, and the chunk's default view is open_side.
    response = await _chunk(tmp_path, f"goal_rule_id=trophy_toss_arm_straight&pro_id={pro}")

    assert response.status_code == 400
    assert "pro_id" in response.json()["detail"]


@pytest.mark.asyncio
async def test_a_chunk_result_carries_the_comparison_only_when_a_pro_is_picked(tmp_path, _reset_chunk_state):
    goal = "behind_server_trophy_toss_arm_vertical"
    plain = await _chunk(tmp_path, f"goal_rule_id={goal}&view=behind_server")
    picked = await _chunk(tmp_path, f"goal_rule_id={goal}&view=behind_server&pro_id=ben_shelton")

    assert plain.status_code == picked.status_code == 200
    assert "pro_comparison" not in plain.json()["results"][0]
    comparison = picked.json()["results"][0]["pro_comparison"]
    assert comparison["pro_id"] == "ben_shelton"
    assert isinstance(comparison["checkpoints"], list)
