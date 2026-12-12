"""P7g: the captain's six on-court clips (p7g_court), scored from committed keypoint and detection
fixtures (tools/left_right_check.py --write-fixtures --write-detections; same stride-2 sampling the
app sends).

Intent: the captain's P7g plan (MYSE-76) and its scoring part: count the serves, score P7e's toss
range on deliberate off-line tosses, and check whether the MYS-67 (racket across at trophy pose) and
MYS-68 (chest flat, open side) goals separate the fault serves from normal ones. Expected readings
below are typed from tools/p7g_court_score.py's printed run on these fixtures, with the frame
counts checked by eye on the clips.
"""

import json
import statistics
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.engine.context import ServeContext
from app.engine.phases import segment_serves
from app.engine.rules import RULES_BY_ID
from app.main import app
from app.models import ServePhase
from tools.p7g_court_score import (
    ASSESSMENT_IMPORTS,
    CHEST_RULE,
    CLIPS,
    TOSS_RULE,
    load_clip,
    racket_up_near_trophy,
    rule_reading,
    serves_of,
    view_of,
)

COUNT_GROUND_TRUTH = Path(__file__).parent.parent / "tools" / "segmentation_count_ground_truth.json"
TOSS_MIN = RULES_BY_ID[TOSS_RULE].threshold_min
TOSS_MAX = RULES_BY_ID[TOSS_RULE].threshold_max


def _toss(stem: str) -> list[float | None]:
    return [rule_reading(TOSS_RULE, seg, ph, pd) for seg, _, ph, pd in serves_of(stem)]


def _chest(stem: str) -> list[float | None]:
    return [rule_reading(CHEST_RULE, seg, ph, pd) for seg, _, ph, pd in serves_of(stem)]


def _racket_up(stem: str) -> list[list[float | None]]:
    return [racket_up_near_trophy(seg, dets, ph[ServePhase.trophy_pose]) for seg, dets, ph, _ in serves_of(stem)]


@pytest.mark.parametrize("stem", CLIPS)
def test_serve_count_matches_the_ground_truth_row(stem):
    entry = json.loads(COUNT_GROUND_TRUTH.read_text())["videos"][f"p7g_court/{stem}.MOV"]
    frames, _ = load_clip(stem)
    counted = len(segment_serves(frames, context=ServeContext(view=view_of(stem))))
    if entry.get("blocking", True):
        assert counted == entry["expected_count"]
    else:
        # open_right_flat_3serve opens with 5.5 s of the camera being set up, counted as a serve.
        assert counted >= entry["expected_count"]


def test_toss_range_flags_every_toss_too_far_right_and_the_two_measured_far_left_ones():
    right = _toss("behind_right_tossright_4serve")
    left = _toss("behind_right_tossleft_4serve")
    assert all(v is not None and v > TOSS_MAX for v in right)
    assert [v is not None and v < TOSS_MIN for v in left] == [False, True, True, False]
    assert left[3] is None  # no toss ball found at racket drop, so no reading and no flag
    assert left[0] == pytest.approx(-0.039, abs=0.01)  # a toss meant to be left, read inside the range


def test_toss_range_also_flags_all_four_normal_serves_because_they_toss_right_of_the_pros_range():
    normal = _toss("behind_right_flat_4serve")
    assert normal == pytest.approx([0.161, 0.180, 0.167, 0.397], abs=0.01)
    assert all(v > TOSS_MAX for v in normal)
    # What the deliberate tosses do separate: every toss meant to go right reads past every normal serve.
    assert min(_toss("behind_right_tossright_4serve")) > max(normal)


def test_racket_height_at_the_exact_trophy_frame_separates_where_a_racket_box_exists():
    normal = [r[1] for clip in ("behind_right_flat_4serve", "behind_right_tossleft_4serve", "behind_right_tossright_4serve")
              for r in _racket_up(clip) if r[1] is not None]
    across = [r[1] for r in _racket_up("behind_right_racketacross_3serve") if r[1] is not None]
    assert min(normal) > 0.4
    assert across == pytest.approx([-0.361], abs=0.01)


def test_racket_height_does_not_yet_separate_across_the_frames_either_side_of_trophy_pose():
    # MYS-67 stays unbuilt: the engine's trophy frame can sit one frame early or late, and one frame
    # after it a normal serve's racket is already as low as the racket held across (-0.195 vs -0.156).
    normal = [v for clip in ("behind_right_tossleft_4serve", "behind_right_tossright_4serve", "behind_right_flat_4serve")
              for r in _racket_up(clip) for v in r if v is not None]
    across = [v for r in _racket_up("behind_right_racketacross_3serve") for v in r if v is not None]
    assert min(normal) < max(across)
    assert sum(r[1] is not None for r in _racket_up("behind_right_racketacross_3serve")) == 1  # of 3 serves


def test_chest_flat_serves_read_lower_than_normal_ones_but_the_ranges_overlap_and_none_reaches_15():
    flat = _chest("open_right_flat_3serve")[1:]  # serve 1 is the camera being set up
    chest_flat = _chest("open_right_chestflat_3serve")
    assert flat == pytest.approx([3.997, 3.746, 1.364], abs=0.05)
    assert chest_flat == pytest.approx([-2.792, 0.177, 3.256, -0.552], abs=0.05)
    assert statistics.median(flat) - statistics.median(chest_flat) > 1.5  # more than the lab's reading error
    assert max(chest_flat) > min(flat)  # but the best chest-flat serve reads above the lowest normal one
    assert max(flat + chest_flat) < 15


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
@pytest.mark.parametrize("stem", ASSESSMENT_IMPORTS)
async def test_assessment_of_each_imported_normal_clip_returns_every_phase_for_every_serve(client, stem):
    # The set-up fragment at the start of open_right_flat_3serve has no release, so it is no serve.
    real = [s for s in serves_of(stem) if s[2][ServePhase.release] is not None]
    assert len(real) == json.loads(COUNT_GROUND_TRUTH.read_text())["videos"][f"p7g_court/{stem}.MOV"]["expected_count"]
    for segment, dets, _, _ in real:
        body = {
            "frames": [f.model_dump() for f in segment],
            "detections": [[d.model_dump() for d in frame] for frame in dets],
            "view": view_of(stem),
        }
        response = await client.post("/v1/analyze", json=body)
        assert response.status_code == 200
        assert len(response.json()["phases"]) == 6
