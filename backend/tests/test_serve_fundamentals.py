"""P7m: two serve fundamentals as Standard checks, and the step-zero tool that sets their bands.

Intent: the approved P7m plan (phases/2026-12-11-p7m-serve-fundamentals). Two behind_server
Standard checks on the hitting wrist's height above the nose in torso lengths: the hand stays low
at trophy pose, and the reach is full at contact. Both read the body only, so shadow swing keeps
them; Assessment shows them with or without a pro; no pro profile grades them. Fixtures are the
committed court-level pro serves and the player's labeled serves, read with the app's own phases.
"""

import functools
import json
import statistics
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.engine.context import ServeContext
from app.engine.phases import segment_serves, slice_detections_by_segments
from app.engine.pros import PROFILES
from app.engine.rules import RULES_BY_ID, STANDARD_ONLY, compute_metric_value
from app.main import app
from tools import serve_fundamentals as sf
from tools.us_open_serves import J

ROOT = Path(__file__).parent
STEM = "behind_right_flat_3serve_30fps_720x1280_galdi"


@functools.cache
def _pros() -> dict:
    return sf.read_pro_serves()


@functools.cache
def _player() -> dict:
    return sf.read_player_serves()


# --- the two rules ---


def test_the_two_checks_are_standard_only_behind_server_rules_on_the_hitting_wrist_and_nose():
    assert set(sf.CHECK_IDS) == STANDARD_ONLY
    low, reach = RULES_BY_ID[sf.HAND_LOW], RULES_BY_ID[sf.FULL_REACH]
    for rule in (low, reach):
        assert (rule.view, rule.metric, rule.joints) == ("behind_server", "y_diff_torso", ["right_wrist", "nose"])
    assert (low.phase.value, low.comparison, low.severity.value) == ("trophy_pose", "lte", "minor")
    assert (reach.phase.value, reach.comparison, reach.severity.value) == ("contact", "gte", "major")
    assert low.message == "Let your hitting arm rise with your legs: keep the hand low as your knees bend most."
    assert reach.message == "Reach up with your trunk to full extension; let the shoulder roll, don't shrug it up."


def test_rules_json_holds_the_bands_the_recorded_numbers_give():
    recorded = json.loads(sf.FUNDAMENTALS.read_text())
    medians = recorded["us_open_pro_medians_at_trophy_pose"]
    margin = recorded["margin"]
    assert sf.hand_low_band(medians["p90"], margin[sf.HAND_LOW]) == recorded["bands"][sf.HAND_LOW] == RULES_BY_ID[sf.HAND_LOW].threshold
    reach = sf.full_reach_band(recorded["lowest_court_pro_reading_at_contact"], margin[sf.FULL_REACH])
    assert reach == recorded["bands"][sf.FULL_REACH] == RULES_BY_ID[sf.FULL_REACH].threshold


def test_no_pro_profile_carries_a_standard_only_check():
    for profile in PROFILES.values():
        assert not STANDARD_ONLY & set(profile["views"]["behind_server"]["rules"])


# --- the bands ---


def test_hand_low_band_is_the_ninetieth_percentile_of_pro_medians_plus_the_margin_rounded_outward():
    # Typed: -0.2221 + 0.117 = -0.1051, which rounds up to -0.10.
    assert sf.hand_low_band(-0.2221, 0.117) == -0.1


def test_full_reach_band_is_the_lowest_pro_reading_less_the_margin_rounded_outward():
    # Typed: 1.0 - 0.125 = 0.875, which rounds down to 0.87.
    assert sf.full_reach_band(1.0, 0.125) == 0.87
    # 0.9645 - 0.1145 is 0.85 on paper and 0.8499999999999999 in floating point.
    assert sf.full_reach_band(0.9645, 0.1145) == 0.85


def test_hand_low_margin_is_the_one_frame_error_and_reach_margin_is_the_phone_shift():
    pros = {
        f"s{i}": {
            sf.HAND_LOW: sf.Reading(f"s{i}", -1.0, 0.10),
            sf.FULL_REACH: sf.Reading(f"s{i}", 1.2, 0.50),
        }
        for i in range(10)
    }
    # The phone shift never widens hand low (it is a separate reported gate), and the contact
    # one-frame error never widens reach.
    for hand_shift in (0.05, 0.14):
        margin = sf.margins(pros, {sf.HAND_LOW: hand_shift, sf.FULL_REACH: 0.12})
        assert margin == {sf.HAND_LOW: pytest.approx(0.10), sf.FULL_REACH: 0.12}


def test_phone_shift_is_the_95th_percentile_at_the_worst_corner():
    # Typed: the second corner's 95th percentile is 0.2 + 0.95 * (0.4 - 0.2) = 0.39.
    assert sf.phone_shift([[0.0, 0.1], [0.2, 0.4]]) == pytest.approx(0.39)


def test_us_open_pro_medians_skip_pros_with_too_few_serves():
    def serve(pro, value):
        return SimpleNamespace(pro=pro, readings={"behind_server": {sf.HAND_LOW: {"value": value, "error": 0.0}}})

    readings = [serve("A", 1.0), serve("A", 2.0), serve("A", 6.0), serve("B", 9.0), serve("B", 9.0)]
    assert sf.us_open_pro_medians(readings, sf.HAND_LOW, 3) == {"A": 2.0}


# --- real serves, read with the app's own phases ---


@pytest.mark.parametrize("serve_id", sorted(_pros()))
def test_every_court_level_pro_serve_passes_both_checks_at_the_frames_the_engine_picks_and_the_labeled_ones(serve_id):
    for rid in sf.CHECK_IDS:
        reading = _pros()[serve_id][rid]
        assert sf.passes(rid, reading.value), (serve_id, rid, reading.value)
        assert sf.passes(rid, reading.labeled_value), (serve_id, rid, reading.labeled_value)


def test_there_are_twenty_pro_serves_and_eighteen_player_serves():
    assert len(_pros()) == 20
    assert len(_player()) == 18


def test_the_checks_flag_the_player_the_way_the_pros_differ_from_them():
    # The player reaches lower than every court-level pro serve and keeps the hitting hand higher
    # at trophy pose; the checks must flag most reach readings and some hand readings. Exact counts
    # live in phases/2026-12-11-p7m-serve-fundamentals/validation.md.
    reach_passes, n = sf.counts(_player(), sf.FULL_REACH)
    hand_passes, _ = sf.counts(_player(), sf.HAND_LOW)
    assert reach_passes < n / 2
    assert hand_passes < n
    assert statistics.median(r[sf.FULL_REACH].value for r in _player().values()) < min(
        r[sf.FULL_REACH].value for r in _pros().values())


# --- Assessment ---


def _payload(stem: str, index: int, **extra) -> dict:
    frames = sf.load_fixture(sf.TESTS / "behind_server" / f"{stem}.json.gz")
    dets = sf._load_detections(sf.TESTS / "behind_server_detections" / f"{stem}.json.gz")
    context = ServeContext(view="behind_server")
    segments = segment_serves(frames, context=context)
    per_segment = slice_detections_by_segments(dets, segments)
    return {
        "frames": [f.model_dump() for f in segments[index - 1]],
        "detections": [[d.model_dump() for d in ds] for ds in per_segment[index - 1]],
        "view": "behind_server",
        **extra,
    }


async def _analyze(body: dict) -> dict:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/v1/analyze", json=body)
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [{}, {"pro_id": "carlos_alcaraz"}, {"swing": "shadow"}, {"swing": "shadow", "pro_id": "ben_shelton"}])
async def test_assessment_shows_both_cues_with_or_without_a_pro_and_in_shadow_swing(extra):
    # The player's first serve of three falls outside both bands (hand too high, reach too low).
    body = await _analyze(_payload(STEM, 1, **extra))
    cues = {c["rule_id"]: c for c in body["cues"]}
    assert {sf.HAND_LOW, sf.FULL_REACH} <= set(cues)
    assert cues[sf.HAND_LOW]["severity"] == "minor"
    assert cues[sf.FULL_REACH]["severity"] == "major"
    if "pro_id" in extra:
        assert not set(sf.CHECK_IDS) & {c["rule_id"] for c in body["pro_comparison"]["checkpoints"]}


@pytest.mark.asyncio
async def test_open_side_assessment_runs_neither_check():
    body = await _analyze({**_payload(STEM, 1), "view": "open_side"})
    assert not set(sf.CHECK_IDS) & {c["rule_id"] for c in body["cues"]}


# --- the phone-position check ---


def _pose(joints: dict[str, tuple[float, float, float]]) -> np.ndarray:
    """A skeleton in court axes from metres, as the dataset holds it (skeleton units)."""
    pose = np.zeros((17, 3))
    for name, xyz in joints.items():
        pose[J[name]] = np.array(xyz) / sf.METERS_PER_UNIT
    return pose


STANDING = {
    "left_shoulder": (-0.2, 0, 1.4), "right_shoulder": (0.2, 0, 1.4),
    "left_hip": (-0.1, 0, 0.9), "right_hip": (0.1, 0, 0.9),
    "nose": (0, 0, 1.6), "right_wrist": (0, 0, 2.0),
}


def test_a_level_phone_reads_a_wrist_over_the_nose_as_its_height_in_torso_lengths():
    # Everything in the plane through the server, camera at the aim height: heights scale by one
    # depth, so the wrist 0.4 m over a nose with a 0.5 m torso reads 0.8 torso lengths.
    frame = sf.pinhole_frame(_pose(STANDING), 3.0, sf.AIM_HEIGHT_M)
    assert compute_metric_value(frame, "y_diff_torso", ["right_wrist", "nose"]) == pytest.approx(0.8)


def test_a_wrist_nearer_the_phone_than_the_nose_reads_higher():
    # Typed by hand: camera 3 m behind, level at 1.0 m. The wrist 1 m nearer is at depth 2 and
    # 1.0 m above the camera: image height 1.0 / 2 = 0.5. The nose at depth 3: 0.6 / 3 = 0.2.
    # The torso (shoulder midpoint 1.4 m, hip midpoint 0.9 m, depth 3) is 0.5 / 3 tall: 0.3 / (0.5 / 3) = 1.8.
    near = {**STANDING, "right_wrist": (0, -1.0, 2.0)}
    frame = sf.pinhole_frame(_pose(near), 3.0, sf.AIM_HEIGHT_M)
    assert compute_metric_value(frame, "y_diff_torso", ["right_wrist", "nose"]) == pytest.approx(1.8)
