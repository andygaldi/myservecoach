"""P7n part 2: one-line drills under cues.

Intent: the task's words. The four drills from the first serve video, each under the cues it names
(service-line whip: shoulder up and shoulders stacked; upward throw: full reach; pull the arm back:
hitting elbow and hitting hand; toss spots: every toss cue), the drill id and text carried per
rule on /v1/analyze, and none for a cue the video gave no drill (chest to the sky waits for its
own drill).

Fixtures are the committed behind-the-server clips (real keypoints, scored as a Standard analysis).
"""

import functools
import gzip
import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.engine.drills import RULE_DRILL, drill_for_rule
from app.engine.rules import RULES_BY_ID
from app.main import app
from tools.left_right_check import load_fixture

FIXTURES = Path(__file__).parent / "fixtures"
# The player's one-serve clips, with the detections the app would post.
CLIPS = ["behind_right_flat_1serve_30fps_720x1280_galdi"]

SERVICE_LINE_WHIP = "Serve from the service line until the shoulder rolls over the ball, then move back."
UPWARD_THROW = "Throw a ball high over the fence; the serve should feel like that throw."
PULL_THE_ARM_BACK = (
    "At the top, hold the shoulder back with your back muscles. "
    "Try it once exaggerated; keep it only if the whip comes."
)
TOSS_SPOTS = "Toss a few spots and leans; keep the pair that whips freest."


@pytest.mark.parametrize("rule_id, drill_id, text", [
    ("behind_server_contact_shoulder_angle", "service_line_whip", SERVICE_LINE_WHIP),
    ("contact_shoulders_stacked", "service_line_whip", SERVICE_LINE_WHIP),
    ("behind_server_contact_full_reach", "upward_throw", UPWARD_THROW),
    ("trophy_hitting_elbow_shoulder_line", "pull_the_arm_back", PULL_THE_ARM_BACK),
    ("behind_server_trophy_hitting_elbow_torso", "pull_the_arm_back", PULL_THE_ARM_BACK),
    ("behind_server_trophy_hitting_hand_low", "pull_the_arm_back", PULL_THE_ARM_BACK),
    ("release_toss_arm_straight", "toss_spots", TOSS_SPOTS),
    ("trophy_toss_arm_vertical", "toss_spots", TOSS_SPOTS),
    ("racket_drop_ball_front", "toss_spots", TOSS_SPOTS),
    ("behind_server_racket_drop_ball_left_right", "toss_spots", TOSS_SPOTS),
])
def test_each_arm_and_toss_cue_gets_the_drill_the_video_gave_it(rule_id, drill_id, text):
    assert drill_for_rule(rule_id) == (drill_id, text)


def test_every_toss_rule_has_the_toss_spots_drill_and_no_other_rule_has_it():
    toss_rules = {rid for rid in RULES_BY_ID if "toss" in rid or "_ball_" in rid}
    assert {rid for rid, drill in RULE_DRILL.items() if drill == "toss_spots"} == toss_rules


def test_chest_to_the_sky_and_the_racket_depth_check_have_no_drill():
    assert drill_for_rule("chest_to_the_sky") is None
    assert drill_for_rule("behind_server_racket_drop_racket_depth") is None


def test_every_drilled_rule_is_a_rule_the_engine_runs():
    assert set(RULE_DRILL) <= set(RULES_BY_ID)


@functools.cache
def _body(clip: str) -> dict:
    frames = load_fixture(FIXTURES / "behind_server" / f"{clip}.json.gz")
    with gzip.open(FIXTURES / "behind_server_detections" / f"{clip}.json.gz", "rt") as f:
        detections = json.load(f)
    return {"frames": [f.model_dump() for f in frames], "detections": detections, "view": "behind_server"}


@pytest.mark.asyncio
async def test_analyze_cues_carry_the_drill_id_and_text_of_their_rule():
    fired = {}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for clip in CLIPS:
            body = (await client.post("/v1/analyze", json=_body(clip))).json()
            for cue in body["cues"]:
                fired[cue["rule_id"]] = (cue["drill_id"], cue["drill"])
    assert fired, "the fixtures should fire at least one cue"
    for rule_id, got in fired.items():
        assert got == drill_for_rule(rule_id) or (got == (None, None) and drill_for_rule(rule_id) is None)
    assert any(drill_id is not None for drill_id, _ in fired.values())


def test_the_app_bundle_holds_exactly_the_drills_the_backend_sends():
    """The goal list and old saved results read the bundled file, so it must not drift."""
    from tools import export_app_drills

    document = json.loads(export_app_drills.APP_FILE.read_text())
    assert document["drills"] == {
        rule_id: {"id": drill_id, "text": text}
        for rule_id in RULE_DRILL
        for drill_id, text in [drill_for_rule(rule_id)]
    }
