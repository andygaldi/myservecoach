"""P7i part 6a: the movement layer.

Intent: the approved P7i movement plan and the task's words. Five events placed from the body
(start 0.4 s before the toss is released, release as the toss wrist rises past the nose, trophy
pose as the front knee's deepest bend, racket drop, contact as the hitting wrist's highest point),
so a shadow swing reads like a court serve; two stretches, start to trophy pose and trophy pose to
contact, resampled to a common length; per feature a median curve and a spread per point that is
never below one pose in time; the response's pro_comparison.movement with gap, spread, grade (gap
over spread: 1 or less match, up to 2 close) and the largest-gap point per stretch and feature,
the pro's moving skeleton, and the release to trophy pose time; step zero's two conditions.

Fixtures are the committed pro serves (real keypoints), hand labels from pro_phase_labels.json,
and the committed profiles. Expected numbers are worked out from the definitions in the plan.
"""

import copy
import functools
import gzip
import json
from pathlib import Path

import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.engine import movement as mv
from app.engine import pros
from app.engine.context import ServeContext
from app.engine.scoring import score_segment
from app.main import app
from app.models import Detection, Keypoint
from tools import pro_movement
from tools.left_right_check import load_fixture
from tools.pro_profile import DEFAULT_LABELS, pro_id

FIXTURES = Path(__file__).parent / "fixtures"
LABELS = json.loads(DEFAULT_LABELS.read_text())
BEHIND = [s for s in LABELS["serves"] if s["view"] == "behind_server"]
ALCARAZ_HELD = ["alcaraz_behind_iw26_02595", "alcaraz_behind_iw26_02768"]
SHELTON_HELD = ["shelton_behind_dec25_03897", "shelton_behind_dec25_04642"]
STRETCH_NAMES = ["start_to_trophy_pose", "trophy_pose_to_contact"]
GRADED_FEATURES = {
    "front knee angle", "back knee angle", "feet apart", "trunk side lean", "hips over the front foot",
    "toss arm from vertical", "hip-shoulder separation", "shoulder coil",
    "hitting forearm from vertical", "body lean over the front foot",
}
# Graded at trophy pose alone as well (6a2): the start stretch's last point against the pro's.
TROPHY_GRADED = ["hitting elbow height", "body lean over the front foot"]


@functools.cache
def _frames(serve_id: str) -> list:
    return load_fixture(FIXTURES / "pro_serves" / f"{serve_id}.json.gz")


@functools.cache
def _detections(serve_id: str) -> list:
    with gzip.open(FIXTURES / "pro_serves_detections" / f"{serve_id}.json.gz", "rt") as f:
        return [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]


def _body(serve_id: str, **extra) -> dict:
    return {
        "frames": [f.model_dump() for f in _frames(serve_id)],
        "detections": [[d.model_dump() for d in dets] for dets in _detections(serve_id)],
        "view": "behind_server",
        **extra,
    }


async def _analyze(body: dict):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/v1/analyze", json=body)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("serve", BEHIND, ids=lambda s: s["id"])
def test_every_event_lands_near_the_hand_label_in_order_with_start_a_lead_before_release(serve):
    events = mv.place_events(_frames(serve["id"]))
    labels = serve["phases"]

    # Contact and trophy pose keep the label tolerances (P7h); release is measured at 0.165 s worst
    # on these 20 serves; racket drop is not graded or timed, so only its order is pinned.
    assert abs(events.contact - labels["contact"]) <= LABELS["tolerances"]["contact"]
    assert abs(events.trophy_pose - labels["trophy_pose"]) <= LABELS["tolerances"]["trophy_pose"]
    assert abs(events.release - labels["release"]) <= 0.17
    assert events.start == pytest.approx(events.release - 0.4)
    assert events.start < events.release < events.trophy_pose < events.racket_drop < events.contact


def test_a_toss_wrist_that_never_rises_past_the_nose_gives_no_release_and_so_no_start():
    frames = copy.deepcopy(_frames(ALCARAZ_HELD[0]))
    for f in frames:
        f.keypoints["left_wrist"] = Keypoint(x=f.keypoints["left_wrist"].x, y=f.keypoints["nose"].y + 0.2, confidence=1.0)

    events = mv.place_events(frames)

    assert (events.release, events.start) == (None, None)
    assert events.contact is not None


def test_events_ignore_ball_boxes_so_a_shadow_swing_places_the_same_events():
    serve = ALCARAZ_HELD[0]
    court = score_segment(_frames(serve), _detections(serve), context=ServeContext(view="behind_server", pro="carlos_alcaraz"))
    shadow = score_segment(_frames(serve), _detections(serve), context=ServeContext(view="behind_server", swing="shadow", pro="carlos_alcaraz"))

    assert shadow.pro_comparison.movement.events == court.pro_comparison.movement.events
    assert shadow.pro_comparison.movement.events["release"] is not None


# ---------------------------------------------------------------------------
# Resampling and features
# ---------------------------------------------------------------------------

def test_a_stretch_resamples_to_21_points_including_both_ends():
    times = np.arange(0.0, 2.0, 0.1)
    ramp = times * 10  # 10 units a second
    at = mv.stretch_times(0.5, 1.5)

    assert len(at) == 21
    assert mv.resample(times, ramp, at) == pytest.approx(np.linspace(5.0, 15.0, 21))


def test_a_stretch_outside_the_clip_or_with_too_few_samples_is_all_missing():
    times = np.arange(0.0, 1.0, 0.1)
    assert np.isnan(mv.resample(times, times, mv.stretch_times(0.5, 1.5))).all()
    sparse = np.full(len(times), np.nan)
    sparse[3] = 1.0
    assert np.isnan(mv.resample(times, sparse, mv.stretch_times(0.2, 0.6))).all()


def test_a_missing_sample_is_bridged_from_its_neighbours():
    times = np.arange(0.0, 1.0, 0.1)
    values = times * 10
    values[4] = np.nan
    assert mv.resample(times, values, np.array([0.4]))[0] == pytest.approx(4.0)


def _feature(name):
    return next(f for f in mv.FEATURES if f.name == name)


def _frame_at_trophy():
    frames = _frames(ALCARAZ_HELD[0])
    events = mv.place_events(frames)
    return min(frames, key=lambda f: abs(f.timestamp - events.trophy_pose))


def _moved(frame, joint, dx=0.0, dy=0.0):
    out = frame.model_copy(deep=True)
    kp = out.keypoints[joint]
    out.keypoints[joint] = Keypoint(x=kp.x + dx, y=kp.y + dy, confidence=kp.confidence)
    return out


def test_shoulder_coil_is_the_signed_image_width_of_the_shoulder_line_in_torsos():
    frame = _frame_at_trophy()
    aspect, torso = frame.aspect_ratio, mv.torso_length(frame)
    base = _feature("shoulder coil").read(frame)

    # Moving the right shoulder 0.02 of the image width to the right widens the line by that much.
    wider = _feature("shoulder coil").read(_moved(frame, "right_shoulder", dx=0.02))
    assert wider - base == pytest.approx(0.02 * aspect / mv.torso_length(_moved(frame, "right_shoulder", dx=0.02)), rel=0.2)
    # Swapping which side each shoulder is on flips the sign: the line turned past side-on reads negative.
    flipped = frame.model_copy(deep=True)
    flipped.keypoints["left_shoulder"], flipped.keypoints["right_shoulder"] = (
        frame.keypoints["right_shoulder"], frame.keypoints["left_shoulder"])
    assert _feature("shoulder coil").read(flipped) == pytest.approx(-base)
    assert torso > 0


def test_feet_apart_is_unsigned_but_hips_over_the_front_foot_is_signed():
    frame = _frame_at_trophy()
    ankle = frame.keypoints["left_ankle"]
    far_right = _moved(frame, "left_ankle", dx=0.3)
    far_left = _moved(frame, "left_ankle", dx=-0.3)

    assert _feature("feet apart").read(far_right) > 0 and _feature("feet apart").read(far_left) > 0
    # The front ankle moving right puts the hips further left of it.
    over = _feature("hips over the front foot")
    assert over.read(far_right) < over.read(frame) < over.read(far_left)
    assert ankle.confidence > 0


def test_ankle_rise_and_the_arms_are_returned_but_not_graded_and_arms_only_after_trophy_pose():
    by_name = {f.name: f for f in mv.FEATURES}
    # Elbow height is graded at trophy pose alone; shoulder tilt moves too much with where the phone
    # stands (tools/shoulder_tilt_perspective.py) and is drawn only.
    assert [n for n, f in by_name.items() if not f.graded] == [
        "hitting elbow height", "shoulder tilt", "ankle rise", "hitting upper arm from torso", "hitting elbow angle"]
    assert by_name["hitting elbow angle"].stretches == ("trophy_pose_to_contact",)
    assert {n for n, f in by_name.items() if f.graded} == GRADED_FEATURES
    assert [n for n, f in by_name.items() if f.trophy_graded] == TROPHY_GRADED
    # The forearm is graded up to trophy pose and only drawn from there to contact.
    forearm = by_name["hitting forearm from vertical"]
    assert (forearm.curve_graded("start_to_trophy_pose"), forearm.curve_graded("trophy_pose_to_contact")) == (True, False)


def test_body_lean_is_the_front_ankle_to_nose_line_from_vertical_positive_toward_the_image_left():
    frame = _frame_at_trophy()
    ankle, nose = frame.keypoints["left_ankle"], frame.keypoints["nose"]
    rise = nose.y - ankle.y
    lean = _feature("body lean over the front foot").read

    # Nose straight above the ankle is upright; a run as long as the rise is 45 degrees, left positive.
    assert lean(_moved(frame, "nose", dx=ankle.x - nose.x)) == pytest.approx(0.0)
    assert lean(_moved(frame, "nose", dx=ankle.x - rise / frame.aspect_ratio - nose.x)) == pytest.approx(45.0)
    assert lean(_moved(frame, "nose", dx=ankle.x + rise / frame.aspect_ratio - nose.x)) == pytest.approx(-45.0)


def test_elbow_height_and_shoulder_tilt_are_vertical_offsets_in_torso_lengths():
    frame = _frame_at_trophy()
    shoulder = frame.keypoints["right_shoulder"]
    torso = mv.torso_length(frame)

    # Elbow a torso above the shoulder reads 1, half a torso below reads -0.5.
    up = _moved(frame, "right_elbow", dy=shoulder.y + torso - frame.keypoints["right_elbow"].y)
    down = _moved(frame, "right_elbow", dy=shoulder.y - torso / 2 - frame.keypoints["right_elbow"].y)
    assert _feature("hitting elbow height").read(up) == pytest.approx(1.0)
    assert _feature("hitting elbow height").read(down) == pytest.approx(-0.5)
    # The toss-side (front) shoulder 0.05 above the hitting-side one reads positive, in torsos.
    raised = _moved(frame, "left_shoulder", dy=shoulder.y + 0.05 - frame.keypoints["left_shoulder"].y)
    assert _feature("shoulder tilt").read(raised) == pytest.approx(0.05 / mv.torso_length(raised))


@pytest.mark.parametrize("offset, grade", [(2.0, "match"), (2.01, "close"), (4.0, "close"), (4.01, "off")])
def test_trophy_pose_grades_the_last_point_alone_against_the_pros_median_and_spread_there(offset, grade):
    entry = {"median": [0.0] * 20 + [10.0], "spread": [99.0] * 20 + [2.0]}
    curve = np.array([0.0] * 20 + [10.0 + offset])

    result = mv.compare_trophy_pose(curve, entry)

    assert result["gap"] == pytest.approx(offset) and result["spread"] == 2.0
    assert result["ratio"] == pytest.approx(offset / 2.0) and result["grade"] == grade
    assert mv.compare_trophy_pose(-curve, entry)["gap"] == pytest.approx(-20 - offset)


def test_a_trophy_pose_reading_the_pose_model_did_not_see_is_left_out():
    entry = {"median": [0.0] * 21, "spread": [1.0] * 21}
    unseen = np.array([0.0] * 20 + [np.nan])
    assert mv.compare_trophy_pose(unseen, entry) is None
    assert mv.compare_trophy_pose(np.zeros(21), {"median": [0.0] * 20 + [None], "spread": [1.0] * 21}) is None


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------

def _entry(spread=2.0):
    return {"median": [0.0] * 21, "spread": [spread] * 21}


@pytest.mark.parametrize("offset, grade", [(2.0, "match"), (2.01, "close"), (4.0, "close"), (4.01, "off")])
def test_a_curve_grades_by_its_rms_gap_over_the_pros_spread(offset, grade):
    result = mv.compare_curve(np.full(21, offset), _entry(2.0))

    assert result["gap"] == pytest.approx(offset)
    assert result["spread"] == pytest.approx(2.0)
    assert result["grade"] == grade


def test_the_largest_gap_is_the_signed_difference_at_its_worst_point_and_where_it_falls():
    curve = np.zeros(21)
    curve[15] = -9.0
    curve[3] = 4.0

    worst = mv.compare_curve(curve, _entry(5.0))["largest_gap"]

    assert worst == {"point": 15, "fraction": 0.75, "gap": -9.0}


def test_points_the_pro_did_not_read_are_left_out_and_a_mostly_unread_curve_is_not_graded():
    entry = _entry(2.0)
    entry["median"][:5] = [None] * 5
    entry["spread"][:5] = [None] * 5
    curve = np.zeros(21)
    curve[:5] = 100.0  # would be off if compared
    assert mv.compare_curve(curve, entry)["grade"] == "match"

    entry["median"][5:15] = [None] * 10
    assert mv.compare_curve(curve, entry) is None


def test_the_timing_feature_is_a_signed_time_gap_graded_over_the_pros_spread():
    entry = {"median": 0.5, "spread": 0.1}

    late = mv.compare_timing(0.75, entry)
    early = mv.compare_timing(0.35, entry)

    assert (late["gap"], late["grade"]) == (pytest.approx(0.25), "off")
    assert (early["gap"], early["grade"]) == (pytest.approx(-0.15), "close")
    assert late["largest_gap"] is None


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------

def test_a_spread_is_never_below_one_pose_in_time_even_when_every_serve_reads_alike():
    # Five copies of one serve have no spread of their own: what is left is the measuring error,
    # one pose (1/15 s) moving the curve, and the timing's floor of one pose.
    frames = _frames(ALCARAZ_HELD[0])
    built = pro_movement.build_movement([frames] * 5)

    spread = np.array(built["stretches"]["trophy_pose_to_contact"]["features"]["front knee angle"]["spread"], dtype=float)
    events = mv.place_events(frames)
    error = mv.pose_shift_error(frames, events, "trophy_pose_to_contact", _feature("front knee angle"))
    assert spread == pytest.approx(error, abs=1e-3)
    assert spread.max() > 5.0  # a fast stretch: one pose moves the knee by many degrees
    assert built["timing"][mv.TIMING_FEATURE]["spread"] == pytest.approx(1 / 15, abs=1e-4)


def test_fewer_than_five_serves_give_no_curve_for_a_stretch():
    built = pro_movement.build_movement([_frames(s["id"]) for s in BEHIND[:4]])

    assert built["stretches"] == {} and built["timing"] == {}


def test_held_out_serves_shape_no_curve_and_are_counted_apart():
    serves = pro_movement.pro_serves(LABELS, "behind_server", FIXTURES / "pro_serves")

    assert {(name, len(g["fit"]), len(g["held"])) for name, g in serves.items()} == {
        ("Carlos Alcaraz", 7, 2), ("Ben Shelton", 9, 2)}
    assert sorted(i for i, _ in serves["Carlos Alcaraz"]["held"]) == ALCARAZ_HELD
    profiles, _ = pro_movement.build_profiles(LABELS, "behind_server", FIXTURES / "pro_serves")
    assert profiles["carlos_alcaraz"]["stretches"]["start_to_trophy_pose"]["serves"] == 7


def test_the_committed_movement_is_what_the_tool_builds_from_the_committed_fixtures():
    profiles, _ = pro_movement.build_profiles(LABELS, "behind_server", FIXTURES / "pro_serves")
    for pid, built in profiles.items():
        committed = pros.PROFILES[pid]["views"]["behind_server"]["movement"]
        assert committed == json.loads(json.dumps(built))


def test_a_skeleton_is_pinned_at_the_mid_hip_in_torso_lengths_with_every_joint_at_every_point():
    skeleton = pros.PROFILES["carlos_alcaraz"]["views"]["behind_server"]["movement"]["stretches"]["start_to_trophy_pose"]["skeleton"]

    assert sorted(skeleton) == sorted(mv.SKELETON_JOINTS)
    assert all(len(points) == 21 for points in skeleton.values())
    # Hips sit either side of the origin; the shoulders about one torso above it.
    for i in range(21):
        hips_x = (skeleton["left_hip"][i][0] + skeleton["right_hip"][i][0]) / 2
        shoulders_y = (skeleton["left_shoulder"][i][1] + skeleton["right_shoulder"][i][1]) / 2
        assert abs(hips_x) < 0.15
        assert 0.7 < shoulders_y < 1.3


# ---------------------------------------------------------------------------
# Engine response
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("swing", ["court", "shadow"])
async def test_a_pro_adds_movement_with_two_stretches_graded_features_and_the_pros_skeleton(swing):
    body = (await _analyze(_body(ALCARAZ_HELD[0], pro_id="carlos_alcaraz", swing=swing))).json()
    movement = body["pro_comparison"]["movement"]

    assert set(movement["events"]) == {"start", "release", "trophy_pose", "racket_drop", "contact"}
    assert [s["stretch"] for s in movement["stretches"]] == STRETCH_NAMES
    first, second = movement["stretches"]
    assert (first["start_event"], first["end_event"]) == ("start", "trophy_pose")
    assert (second["start_event"], second["end_event"]) == ("trophy_pose", "contact")
    assert first["start_time"] == pytest.approx(movement["events"]["start"])
    graded = {f["feature"] for f in first["features"] if f["graded"]}
    assert graded == GRADED_FEATURES | {mv.TIMING_FEATURE, "hitting elbow height"}
    # A trophy-pose reading sits beside the curve grade, once per feature graded there, with no
    # largest-gap point of its own; the curve readings carry no `point`.
    at_trophy = [f for f in first["features"] if f["point"] == "trophy_pose"]
    assert sorted(f["feature"] for f in at_trophy) == sorted(TROPHY_GRADED)
    assert all(f["graded"] and f["largest_gap"] is None and f["grade"] in {"match", "close", "off"} for f in at_trophy)
    assert {f["point"] for f in first["features"] if f not in at_trophy} == {None}
    # Drawn only: the shoulder-tilt curve, the elbow-height curve, and the forearm after trophy pose.
    drawn = {f["feature"]: f["grade"] for f in first["features"] if f["feature"] in {"shoulder tilt", "hitting elbow height"} and f["point"] is None}
    assert drawn == {"shoulder tilt": None, "hitting elbow height": None}
    forearm_after = next(f for f in second["features"] if f["feature"] == "hitting forearm from vertical")
    assert (forearm_after["graded"], forearm_after["grade"]) == (False, None)
    assert mv.TIMING_FEATURE not in {f["feature"] for f in second["features"]}
    for stretch in movement["stretches"]:
        for f in stretch["features"]:
            assert f["spread"] > 0
            assert f["ratio"] == pytest.approx(abs(f["gap"]) / f["spread"], rel=1e-6) or f["feature"] != mv.TIMING_FEATURE
            assert (f["grade"] is None) == (not f["graded"])
        assert len(stretch["skeleton"]) == 13 and all(len(p) == 21 for p in stretch["skeleton"].values())
    knee = next(f for f in first["features"] if f["feature"] == "front knee angle")
    assert set(knee["largest_gap"]) == {"point", "fraction", "gap"}


@pytest.mark.asyncio
@pytest.mark.parametrize("pro", [("carlos_alcaraz", ALCARAZ_HELD), ("ben_shelton", SHELTON_HELD)], ids=lambda p: p[0])
async def test_leg_rows_come_after_every_arm_and_toss_row_in_each_stretch(pro):
    """P7n part 2, the legs answer after-arm: knee angles, feet apart and hips over the front foot
    sort after the other rows, each group keeping its own order."""
    pro_id_, serves = pro
    legs = {"front knee angle", "back knee angle", "feet apart", "hips over the front foot"}
    body = (await _analyze(_body(serves[0], pro_id=pro_id_))).json()
    for stretch in body["pro_comparison"]["movement"]["stretches"]:
        names = [f["feature"] for f in stretch["features"]]
        flags = [n in legs for n in names]
        assert any(flags) and not all(flags)
        assert flags == sorted(flags), f"a leg row sits before an arm row in {stretch['stretch']}: {names}"
        feature_order = [f.name for f in mv.FEATURES]
        for group in ([n for n in names if n in legs], [n for n in names if n not in legs and n != mv.TIMING_FEATURE]):
            assert group == sorted(group, key=feature_order.index)


@pytest.mark.asyncio
async def test_without_a_pro_there_is_no_movement_and_a_pro_without_curves_for_the_view_adds_none(monkeypatch):
    plain = (await _analyze(_body(ALCARAZ_HELD[0]))).json()
    assert "pro_comparison" not in plain

    stripped = copy.deepcopy(pros.PROFILES)
    del stripped["carlos_alcaraz"]["views"]["behind_server"]["movement"]
    monkeypatch.setattr(pros, "PROFILES", stripped)
    body = (await _analyze(_body(ALCARAZ_HELD[0], pro_id="carlos_alcaraz"))).json()
    assert "movement" not in body["pro_comparison"] and body["pro_comparison"]["checkpoints"]


@pytest.mark.parametrize("serve, own, other", [(s, "carlos_alcaraz", "ben_shelton") for s in ALCARAZ_HELD]
                         + [(s, "ben_shelton", "carlos_alcaraz") for s in SHELTON_HELD])
def test_each_pros_held_out_serves_grade_match_or_close_on_every_graded_feature_against_their_own_profile(serve, own, other):
    grades = pro_movement.graded_readings(_frames(serve), pros.PROFILES[own]["views"]["behind_server"]["movement"])
    against_other = pro_movement.graded_readings(_frames(serve), pros.PROFILES[other]["views"]["behind_server"]["movement"])

    # Start stretch: 10 graded curves, the release to trophy pose time and 2 trophy-pose readings;
    # trophy pose to contact: the 8 graded curves left once the forearm is only drawn (body lean is
    # a start-stretch feature).
    assert len(grades) == 10 + 1 + 2 + 8
    assert {f for (_, f) in grades if f.endswith("at trophy pose")} == {f"{n} at trophy pose" for n in TROPHY_GRADED}
    assert set(grades.values()) <= {"match", "close"}
    # The other pro's profile grades the same serve no better: the pick matters.
    rank = {"match": 0, "close": 1, "off": 2}
    assert sum(rank[g] for g in against_other.values()) > sum(rank[g] for g in grades.values())


def test_a_clip_that_starts_too_late_for_the_lead_in_omits_the_start_stretch_not_guesses_it():
    frames = _frames(ALCARAZ_HELD[0])
    release = mv.place_events(frames).release
    late = [f for f in frames if f.timestamp >= release - 0.2]

    result = mv.compare_movement(late, pros.PROFILES["carlos_alcaraz"]["views"]["behind_server"]["movement"])

    assert [s["stretch"] for s in result["stretches"]] == ["trophy_pose_to_contact"]
    assert result["events"]["start"] < late[0].timestamp


def _without_joint(frames, joint):
    frames = copy.deepcopy(frames)
    for f in frames:
        kp = f.keypoints[joint]
        f.keypoints[joint] = Keypoint(x=kp.x, y=kp.y, confidence=0.0)
    return frames


def test_a_joint_the_pose_model_did_not_see_drops_only_the_features_that_need_it():
    frames = _without_joint(_frames(ALCARAZ_HELD[0]), "right_ankle")

    result = mv.compare_movement(frames, pros.PROFILES["carlos_alcaraz"]["views"]["behind_server"]["movement"])
    names = {f["feature"] for f in result["stretches"][0]["features"]}

    assert not names & {"back knee angle", "feet apart", "ankle rise"}
    assert {"front knee angle", "shoulder coil", "trunk side lean"} <= names


def test_a_front_knee_that_is_never_seen_leaves_trophy_pose_and_both_stretches_unplaced():
    frames = _without_joint(_frames(ALCARAZ_HELD[0]), "left_ankle")

    result = mv.compare_movement(frames, pros.PROFILES["carlos_alcaraz"]["views"]["behind_server"]["movement"])

    assert result["events"]["trophy_pose"] is None and result["events"]["contact"] is not None
    assert result["stretches"] == []


# ---------------------------------------------------------------------------
# Step zero
# ---------------------------------------------------------------------------

def _movement(shifts: dict[str, float]) -> dict:
    stretch = {"serves": 9, "features": {
        f.name: {"median": [shifts.get(f.name, 0.0)] * 21, "spread": [1.0] * 21} for f in mv.FEATURES if f.graded}}
    timing = {mv.TIMING_FEATURE: {"n": 9, "median": 0.5, "spread": 0.1}}
    return {"points": 21, "stretches": {"start_to_trophy_pose": stretch}, "timing": timing}


def test_a_feature_separates_the_pros_only_when_each_grades_off_against_the_other():
    profiles = {"a": _movement({}), "b": _movement({"shoulder coil": 3.0, "feet apart": 3.0, "front knee angle": 1.5})}

    both, either = pro_movement.separation(profiles)

    # 3 spreads apart is off both ways; 1.5 is close both ways and never off.
    assert sorted(f for _, f in both) == ["feet apart", "shoulder coil"]
    assert sorted(f for _, f in either) == ["feet apart", "shoulder coil"]


def test_step_zero_reads_a_looser_either_direction_count_beside_the_gate():
    # The pros' spreads differ, so the same 2.5-unit gap is off against the tighter one and close against the wider.
    a, b = _movement({}), _movement({"shoulder coil": 2.5})
    b["stretches"]["start_to_trophy_pose"]["features"]["shoulder coil"]["spread"] = [2.0] * 21
    a["stretches"]["start_to_trophy_pose"]["features"]["shoulder coil"]["spread"] = [1.0] * 21

    both, either = pro_movement.separation({"a": a, "b": b})

    assert both == {} and [f for _, f in either] == ["shoulder coil"]


def test_the_real_pros_pass_step_zero_with_four_features_off_both_ways():
    profiles, serves = pro_movement.build_profiles(LABELS, "behind_server", FIXTURES / "pro_serves")
    text, ok = pro_movement.report(profiles, serves, LABELS, "behind_server", FIXTURES / "pro_serves", FIXTURES / "pro_serves_detections")

    both, either = pro_movement.separation(profiles)
    # 6a found one (the release to trophy pose time); the forearm curve, elbow height and body lean at
    # trophy pose join it. Body lean over the whole stretch grades off one way and close the other.
    assert sorted(f for _, f in both) == sorted([
        mv.TIMING_FEATURE, "hitting forearm from vertical", "hitting elbow height at trophy pose", "body lean over the front foot at trophy pose"])
    assert {f for _, f in either} - {f for _, f in both} == {"front knee angle", "body lean over the front foot"}
    assert ok is True and "CONTINUE to 6b." in text
    assert "Held-out serves of each pro grade match or close on every graded feature against their own profile: yes." in text


def test_step_zero_stops_when_too_few_features_grade_off_both_ways_though_each_pro_matches_their_own_serves(monkeypatch):
    profiles, serves = pro_movement.build_profiles(LABELS, "behind_server", FIXTURES / "pro_serves")
    both, _ = pro_movement.separation(profiles)
    monkeypatch.setattr(pro_movement, "MIN_SEPARATING", len(both) + 1)

    text, ok = pro_movement.report(profiles, serves, LABELS, "behind_server", FIXTURES / "pro_serves", FIXTURES / "pro_serves_detections")

    assert ok is False and "STOP: report before 6b." in text
    assert "against their own profile: yes." in text


def test_the_tool_writes_movement_into_each_pros_view_and_exits_0_when_step_zero_passes(tmp_path, monkeypatch, capsys):
    for pid in ("ben_shelton", "carlos_alcaraz"):
        (tmp_path / f"{pid}.json").write_text(json.dumps({"views": {"behind_server": {"rules": {}}}}))
    monkeypatch.setattr("sys.argv", ["pro_movement.py", "--out-dir", str(tmp_path)])

    assert pro_movement.main() == 0
    written = json.loads((tmp_path / "ben_shelton.json").read_text())["views"]["behind_server"]
    assert written["rules"] == {} and set(written["movement"]["stretches"]) == set(STRETCH_NAMES)
    assert "CONTINUE" in capsys.readouterr().out
    assert pro_id("Ben Shelton") == "ben_shelton"


def test_step_zero_stops_when_a_pros_own_held_out_serves_grade_off_against_their_profile():
    profiles, serves = pro_movement.build_profiles(LABELS, "behind_server", FIXTURES / "pro_serves")
    broken = copy.deepcopy(profiles)
    for stretch in broken["carlos_alcaraz"]["stretches"].values():
        stretch["features"]["shoulder coil"]["median"] = [v + 100 for v in stretch["features"]["shoulder coil"]["median"]]

    text, ok = pro_movement.report(broken, serves, LABELS, "behind_server", FIXTURES / "pro_serves", FIXTURES / "pro_serves_detections")

    assert ok is False
    assert "against their own profile: NO." in text
