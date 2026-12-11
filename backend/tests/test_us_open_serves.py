"""Tests for tools/us_open_serves.py on synthetic skeletons: no dataset files needed."""

import csv
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.rules import compute_metric_value
from tools import us_open_serves as u
from tools.us_open_serves import J

FPS = 60
LEAD = 40  # standing frames before the toss: more than QUIET_STANCE_BEFORE_CONTACT before contact
CONTACT = LEAD + 70
TROPHY = LEAD + 48


def _arm(shoulder: np.ndarray, from_down_deg: float, length: float = 0.55) -> tuple[np.ndarray, np.ndarray]:
    """A straight arm hanging at `from_down_deg` (0 = down, 180 = straight up), swinging in the
    plane that holds the vertical and the net direction."""
    t = math.radians(from_down_deg)
    d = np.array([0.0, math.sin(t), -math.cos(t)])
    return shoulder + d * length / 2, shoulder + d * length


def _ramp(i: int, start: int, end: int, a: float, b: float) -> float:
    if i <= start:
        return a
    if i >= end:
        return b
    return a + (b - a) * (i - start) / (end - start)


def synthetic_serve(n: int = LEAD + 90) -> np.ndarray:
    """A right-handed serve in court axes (x to the server's right, y to the net, z up), the pelvis
    over the middle of the feet while standing: the toss arm rises past the nose around LEAD + 22,
    the front knee bends deepest at TROPHY and the hitting arm peaks straight up at CONTACT."""
    k = np.zeros((n, 17, 3))
    for frame in range(n):
        i, trophy, contact = frame - LEAD, TROPHY - LEAD, CONTACT - LEAD
        bend = _ramp(i, 20, trophy, 0.0, 0.25) if i <= trophy else _ramp(i, trophy, 65, 0.25, 0.0)
        drop = bend * 0.5
        hip_z = 0.75 - drop
        k[frame, J["pelvis"]] = (0, 0, hip_z)
        for side, x, foot_y in (("left", -0.1, 0.1), ("right", 0.1, -0.1)):
            k[frame, J[f"{side}_hip"]] = (x, 0, hip_z)
            k[frame, J[f"{side}_knee"]] = (x, foot_y + bend, 0.42 - drop * 0.3)
            k[frame, J[f"{side}_ankle"]] = (x, foot_y, 0.05)
        top = 1.15 - drop
        k[frame, J["spine"]] = (0, 0, hip_z + 0.2)
        k[frame, J["neck"]] = (0, 0, top)
        k[frame, J["nose"]] = (0, 0.05, top + 0.1)
        k[frame, J["head"]] = (0, 0, top + 0.17)
        toss = _ramp(i, 10, 30, 0.0, 170.0) if i < 60 else _ramp(i, 60, 75, 170.0, 30.0)
        hit = 20.0 if i <= 55 else (_ramp(i, 55, contact, 20.0, 179.0) if i <= contact else _ramp(i, contact, 85, 179.0, 60.0))
        for side, x, angle in (("left", -0.18, toss), ("right", 0.18, hit)):
            shoulder = np.array([x, 0.0, top])
            k[frame, J[f"{side}_shoulder"]] = shoulder
            k[frame, J[f"{side}_elbow"]], k[frame, J[f"{side}_wrist"]] = _arm(shoulder, angle)
    return k


def as_file(k: np.ndarray) -> np.ndarray:
    """The dataset's own axes: a mirror image along the first axis."""
    raw = k.copy()
    raw[..., 0] = -raw[..., 0]
    return raw


def test_court_frame_turns_the_files_mirror_image_into_a_real_body():
    k = synthetic_serve()
    court = u.court_frame(as_file(k))
    assert court[0, J["right_shoulder"], 0] > 0 > court[0, J["left_shoulder"], 0]
    np.testing.assert_allclose(court, k)


def test_mirror_reads_a_left_handed_serve_as_right_handed():
    k = synthetic_serve()
    lefty = u.mirror(k)
    # The hitting arm of the mirrored serve is the left arm, on the server's left.
    assert int(np.argmax(lefty[:, J["left_wrist"], 2])) == CONTACT
    assert lefty[0, J["left_shoulder"], 0] < 0
    np.testing.assert_allclose(u.mirror(lefty), k)


def test_level_turns_away_the_cameras_downward_look():
    k = synthetic_serve()
    pitch = 20.0
    t = math.radians(pitch)
    # What a camera looking down by `pitch` records: the body leans toward the camera (-y).
    seen = k.copy()
    seen[..., 1] = k[..., 1] * math.cos(t) - k[..., 2] * math.sin(t)
    seen[..., 2] = k[..., 1] * math.sin(t) + k[..., 2] * math.cos(t)
    assert u.quiet_stance_lean(seen, CONTACT) == pytest.approx(pitch, abs=1e-6)
    levelled = u.level(seen, pitch)
    expected = k.copy()
    expected[..., 2] -= 0.05  # each frame's lower ankle sits at 0
    np.testing.assert_allclose(levelled, expected, atol=1e-9)


def test_quiet_stance_lean_needs_frames_well_before_contact():
    k = synthetic_serve()
    assert u.quiet_stance_lean(k[LEAD:], CONTACT - LEAD) is None


def test_estimate_pitch_is_the_median_lean():
    assert u.estimate_pitch([10.0, 30.0, 18.0]) == 18.0


def test_handedness_and_contact_come_from_the_wrists():
    k = synthetic_serve()
    assert u.contact_index(k) == CONTACT
    assert u.reads_right_handed(k)
    assert not u.reads_right_handed(u.mirror(k))


def test_serve_events_follow_the_body():
    k = synthetic_serve()
    events = u.serve_events(k)
    toss, nose = k[:, J["left_wrist"], 2], k[:, J["nose"], 2]
    first_above = next(i for i in range(len(k)) if toss[i] > nose[i])
    assert events["release"] == first_above
    assert LEAD + 20 < events["release"] < LEAD + 25
    assert events["trophy_pose"] == TROPHY
    assert events["contact"] == CONTACT
    assert events["racket_drop"] is None or TROPHY < events["racket_drop"] < CONTACT


def test_release_is_not_placed_when_the_clip_starts_with_the_toss_arm_up():
    k = synthetic_serve()[LEAD + 35:]
    events = u.serve_events(k)
    assert events["release"] is None
    assert events["trophy_pose"] == TROPHY - LEAD - 35


def test_plausible_rejects_a_folded_knee():
    k = synthetic_serve()
    events = u.serve_events(k)
    assert u.plausible(k, events)
    folded = k.copy()
    folded[TROPHY, J["left_ankle"]] = folded[TROPHY, J["left_hip"]] + np.array([0.0, 0.05, 0.0])
    assert not u.plausible(folded, events)


def test_to_frames_projects_for_each_view_in_the_apps_convention():
    k = synthetic_serve()
    behind = u.to_frames(k, "behind_server")
    side = u.to_frames(k, "open_side")
    assert len(behind) == len(k)
    assert behind[1].timestamp == pytest.approx(1 / FPS, abs=1e-4)
    f = behind[CONTACT]
    # Behind the server image x is the server's right; up is up.
    assert f.keypoints["right_shoulder"].x > f.keypoints["left_shoulder"].x
    assert f.keypoints["right_wrist"].y > f.keypoints["right_shoulder"].y
    assert f.keypoints["neck"].x == pytest.approx((f.keypoints["left_shoulder"].x + f.keypoints["right_shoulder"].x) / 2)
    # From the open side image x is toward the net: the front foot sits right of the back foot.
    s = side[0]
    assert s.keypoints["left_ankle"].x > s.keypoints["right_ankle"].x
    assert {"neck", "pelvis", "nose"} <= set(s.keypoints)


def test_image_readings_match_3d_for_a_movement_in_the_image_plane():
    k = synthetic_serve()
    frames = u.to_frames(k, "open_side")  # the arms swing in the y-z plane, the open side's image
    joints = ["left_shoulder", "left_elbow", "left_wrist"]
    for i in (0, LEAD + 25, TROPHY):
        assert compute_metric_value(frames[i], "angle", joints) == pytest.approx(u.metric_3d(k[i], "angle", joints), abs=1e-3)
    joints = ["right_shoulder", "right_wrist"]
    assert compute_metric_value(frames[CONTACT - 5], "angle_from_vertical", joints) == pytest.approx(
        u.metric_3d(k[CONTACT - 5], "angle_from_vertical", joints), abs=1e-3)


def test_metric_3d_reads_sideways_along_the_views_image_x():
    pose = synthetic_serve()[0]
    joints = ["left_ankle", "right_ankle"]
    # Behind: the left ankle is 0.2 left of the right one; open side: 0.2 nearer the net.
    torso = u.torso_3d(pose)
    assert u.metric_3d(pose, "x_diff_torso", joints, "behind_server") == pytest.approx(-0.2 / torso)
    assert u.metric_3d(pose, "x_diff_torso", joints, "open_side") == pytest.approx(0.2 / torso)
    assert u.metric_3d(pose, "y_diff", ["nose", "neck"]) == pytest.approx(0.1)


def test_depth_recovery_is_one_for_a_rigid_skeleton_and_a_third_for_a_flattened_one():
    k = synthetic_serve()
    bones = u.DEPTH_BONES["upper arms"] + u.DEPTH_BONES["forearms"]
    # Raw camera axes behind the server: depth is the second axis.
    assert u.depth_recovery([k], bones) == pytest.approx(1.0, abs=0.02)
    flat = k.copy()
    flat[..., 1] /= 3
    # The flattened arm's full length is shorter too, so the share lands near, not at, a third.
    assert 0.2 < u.depth_recovery([flat], bones) < 0.45


def test_body_rules_leave_out_ball_and_racket_rules():
    ids = {m.id for m in u.body_rules("behind_server")}
    assert "behind_server_trophy_toss_arm_vertical" in ids
    assert not any("ball" in i or "racket" in i for i in ids)


def _write_dataset(tmp_path: Path, serves: dict[str, tuple[str, np.ndarray]]) -> Path:
    (tmp_path / "keypoints").mkdir()
    with (tmp_path / "metadata.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["filename", "match_id", "server", "serve_number", "quality_label"])
        w.writeheader()
        for name, (pro, k) in serves.items():
            w.writerow({"filename": name, "match_id": "m1", "server": pro, "serve_number": 1, "quality_label": 3})
            np.save(tmp_path / "keypoints" / name, as_file(k))
    return tmp_path


def test_read_dataset_reads_serves_and_says_why_others_are_left_out(tmp_path):
    k = synthetic_serve()
    swapped = k[:, u._MIRRORED_ORDER]  # arm labels swapped, body unmoved
    data = _write_dataset(tmp_path, {
        "a.npy": ("Pro A", k), "b.npy": ("Pro A", swapped), "c.npy": ("Beatriz Haddad Maia", u.mirror(k)),
    })
    readings, skipped, pitch = u.read_dataset(data, 3.0, None)
    assert pitch.overall == pytest.approx(0.0, abs=1e-6) and pitch.serves == 2
    assert pitch.per_match == {}  # too few serves for a match of its own
    assert skipped == {"arm labels swapped": 1}
    assert [r.pro for r in readings] == ["Pro A", "Beatriz Haddad Maia"]
    lefty = readings[1]
    assert lefty.handedness == "left"
    assert lefty.phases == readings[0].phases
    for view in u.VIEWS:
        assert lefty.readings[view].keys() == readings[0].readings[view].keys()
        for rule, value in readings[0].readings[view].items():
            assert lefty.readings[view][rule]["value"] == pytest.approx(value["value"], abs=1e-6)
    toss = readings[0].readings["behind_server"]["behind_server_trophy_toss_arm_straight"]
    assert toss["value"] == pytest.approx(180.0, abs=1e-3)


def test_agreement_uses_the_fixtures_one_frame_error():
    a = u.agreement([150.0, 152.0, 154.0], [140.0, 141.0, 142.0], [5.0] * 9 + [20.0])
    assert a["median_gap"] == pytest.approx(11.0)
    assert a["one_frame_error_p90"] == pytest.approx(6.5)
    assert a["agrees"] is False


def test_robust_range_widens_the_middle_spread_by_the_one_frame_error():
    values = list(range(101))  # p5 = 5, p95 = 95
    assert u.robust_range("angle", [float(v) for v in values], [2.0] * 10) == (3.0, 97.0)
    assert u.robust_range("y_diff_torso", [v / 100 for v in values], [0.1] * 10) == (-0.05, 1.05)


def test_share_outside_follows_the_rule_comparison():
    assert u.share_outside([1, 2, 3, 4], {"comparison": "gte", "threshold": 3}) == 0.5
    assert u.share_outside([1, 2, 3, 4], {"comparison": "lte", "threshold": 1}) == 0.75
    assert u.share_outside([1, 2, 3, 4], {"comparison": "range", "threshold_min": 2, "threshold_max": 3}) == 0.5


def test_measure_pitch_gives_a_match_with_enough_serves_its_own(tmp_path):
    k = synthetic_serve()
    t = math.radians(12.0)
    tilted = k.copy()
    tilted[..., 1] = k[..., 1] * math.cos(t) - k[..., 2] * math.sin(t)
    tilted[..., 2] = k[..., 1] * math.sin(t) + k[..., 2] * math.cos(t)
    serves = {f"a{i}.npy": ("Pro A", tilted) for i in range(u.MIN_SERVES_FOR_MATCH_PITCH)}
    data = _write_dataset(tmp_path, serves | {"b.npy": ("Pro B", k)})
    rows = u.read_metadata(data / "metadata.csv")
    for row in rows:
        row["match_id"] = "m2" if row["filename"] == "b.npy" else "m1"
    pitch = u.measure_pitch(rows, data / "keypoints")
    assert pitch.of("m1") == pytest.approx(12.0, abs=1e-6)
    assert pitch.of("m2") == pitch.overall == pytest.approx(12.0, abs=1e-6)  # median of six serves
