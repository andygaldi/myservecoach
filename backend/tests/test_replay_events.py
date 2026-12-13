"""P7i part 6b: what the side-by-side replay reads from the engine.

Intent: the approved 6b plan and the captain's answer on MYSE-96. The replay plays the pro's moving
skeleton in real time from the toss release, so the pro's profile carries each event's time from
the release, and the response hands it to the app beside the player's own events. Racket drop is not
ticked for Shelton (his drop reads 0.25 to 0.30 s early on 9 of 11 serves). A Set Goal session has
no /v1/analyze response, so its chunk results carry the serve's poses and body-placed events.

Fixtures are the committed pro serves and committed profiles; expected values come from the
profiles' own timing and from the segment the endpoint sliced.
"""

import json
from pathlib import Path

import pytest

from app.engine import movement as mv
from app.engine.context import ServeContext
from app.engine.scoring import score_segment
from test_goal_session_endpoint import _make_video, _override, _wrist_ys_with_single_peak
from test_pro_movement import ALCARAZ_HELD, SHELTON_HELD, _detections, _frames

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services import goal_session_buffer

PROS = Path(__file__).parent.parent / "pros"


def _profile_events(pro: str) -> dict:
    movement = json.loads((PROS / f"{pro}.json").read_text())["views"]["behind_server"]["movement"]
    return movement["events"]


@pytest.mark.parametrize("pro", ["carlos_alcaraz", "ben_shelton"])
def test_a_pros_events_run_from_the_release_in_the_order_of_the_motion(pro):
    events = _profile_events(pro)

    assert events["start"] == -mv.LEAD_SECONDS
    assert events["release"] == 0
    assert events["release"] < events["trophy_pose"] < events["contact"]


def test_the_trophy_pose_offset_is_the_profiles_own_release_to_trophy_pose_time():
    for pro in ("carlos_alcaraz", "ben_shelton"):
        movement = json.loads((PROS / f"{pro}.json").read_text())["views"]["behind_server"]["movement"]
        assert movement["events"]["trophy_pose"] == pytest.approx(movement["timing"][mv.TIMING_FEATURE]["median"], abs=1e-3)


def test_shelton_carries_no_racket_drop_and_alcaraz_does():
    assert "racket_drop" not in _profile_events("ben_shelton")
    alcaraz = _profile_events("carlos_alcaraz")
    assert alcaraz["trophy_pose"] < alcaraz["racket_drop"] < alcaraz["contact"]


@pytest.mark.parametrize("pro,serve", [("carlos_alcaraz", ALCARAZ_HELD[0]), ("ben_shelton", SHELTON_HELD[0])])
def test_the_response_hands_over_the_pros_events_without_a_racket_drop_the_profile_cannot_vouch_for(pro, serve):
    scored = score_segment(_frames(serve), _detections(serve), context=ServeContext(view="behind_server", pro=pro))

    assert scored.pro_comparison.movement.pro_events == _profile_events(pro)


@pytest.mark.asyncio
async def test_a_goal_chunk_result_carries_the_serves_poses_and_its_body_placed_contact(tmp_path):
    goal_session_buffer.clear_all()
    peak = 3
    video = tmp_path / "clip.mp4"
    _make_video(video, num_frames=90)
    _override(_wrist_ys_with_single_peak(count=30, peak_index=peak))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/v1/goal/session/chunk?session_id=replay&goal_rule_id=trophy_toss_arm_straight&stride=3",
                content=video.read_bytes(),
            )
    finally:
        goal_session_buffer.clear_all()
        from app.services.object_detection import get_object_detection_model
        from app.services.pose_model import get_pose_model
        app.dependency_overrides.pop(get_pose_model, None)
        app.dependency_overrides.pop(get_object_detection_model, None)

    replay = response.json()["results"][0]["replay"]
    times = [f["timestamp"] for f in replay["frames"]]
    assert times == sorted(times) and len(times) > 3
    # The scripted wrist peaks at sample 3: stride 3 at 30 fps puts it at 3 * 0.1 s.
    assert replay["events"]["contact"] == pytest.approx(peak * 0.1)
    assert replay["events"]["contact"] in times
