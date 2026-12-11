"""Tests for tools/serve_movement.py on synthetic skeletons and series: no dataset files needed."""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from tests.test_us_open_serves import CONTACT, TROPHY, synthetic_serve
from tools import serve_movement as sm
from tools import us_open_serves as uo
from tools.us_open_serves import J

N = sm.POINTS_PER_SEGMENT


def test_turn_reads_square_side_on_and_past_side_on_either_way():
    pose = np.zeros((17, 3))
    pose[J["left_hip"]] = (-0.1, 0.0, 0.0)
    pose[J["right_hip"]] = (0.1, 0.0, 0.0)
    assert sm._turn(pose, "left_hip", "right_hip") == pytest.approx(0.0)
    pose[J["right_hip"]] = (-0.1, -0.2, 0.0)  # right hip straight back: side-on
    assert sm._turn(pose, "left_hip", "right_hip") == pytest.approx(90.0)
    pose[J["right_hip"]] = (-0.2, -0.1, 0.0)  # turned past side-on
    assert sm._turn(pose, "left_hip", "right_hip") == pytest.approx(180 - math.degrees(math.atan2(0.1, 0.1)))
    flipped = pose.copy()
    flipped[:, 1] *= -1  # the same line with its depth on the wrong side
    assert sm._turn(flipped, "left_hip", "right_hip") == pytest.approx(sm._turn(pose, "left_hip", "right_hip"))


def test_trunk_lean_signs():
    pose = np.zeros((17, 3))
    pose[J["neck"]] = (-0.1, 0.1, 0.1)
    assert sm._tilt_3d(pose, 0) == pytest.approx(45.0)  # toward the server's left
    assert sm._tilt_3d(pose, 1) == pytest.approx(45.0)  # toward the net


def test_image_and_3d_features_agree_for_a_movement_across_the_image():
    k = synthetic_serve()
    # The synthetic body sits in the x-z plane apart from its arms and knees, which swing toward
    # the net; trunk lean and ankle rise lie across the behind-the-server image.
    s3 = sm.series_3d(k)
    s2 = sm.series_2d(uo.to_frames(k, "behind_server"))
    for name in ("trunk lean to the left", "back ankle above front ankle"):
        np.testing.assert_allclose(s2[name], s3[name], atol=1e-6)


def test_normalize_resamples_each_segment_between_events():
    times = np.arange(0, 2.0, 0.01)
    values = times * 10  # a straight line: the resampled value is 10 times the sampled time
    events = {"lead": 0.2, "release": 0.6, "trophy_pose": 1.0, "racket_drop": 1.6, "contact": 1.8}
    out = sm.normalize(times, values, events)
    assert len(out) == len(sm.SEGMENTS) * N + 1
    assert out[sm.point_of("release")] == pytest.approx(6.0)
    assert out[sm.point_of("trophy_pose") + N // 2] == pytest.approx(13.0)  # halfway to racket drop
    assert out[sm.point_of("contact")] == pytest.approx(18.0)


def test_normalize_leaves_uncovered_segments_blank():
    times = np.arange(0.5, 2.0, 0.01)
    values = np.ones_like(times)
    events = sm.event_times({"release": 0.7, "trophy_pose": 1.0, "racket_drop": None, "contact": 1.8})
    assert events["lead"] == pytest.approx(0.3)
    out = sm.normalize(times, values, events)
    assert np.isnan(out[:N]).all()  # the lead-in starts before the clip
    assert not np.isnan(out[N:2 * N]).any()  # release to trophy pose
    assert np.isnan(out[2 * N:4 * N]).all()  # no racket drop
    assert out[-1] == 1.0


def test_describe_point_names_events_and_shares():
    assert sm.describe_point(sm.point_of("trophy_pose")) == "trophy_pose"
    assert sm.describe_point(sm.point_of("trophy_pose") + N // 4) == "25% of trophy_pose to racket_drop"
    assert sm.describe_point(sm.point_of("contact")) == "contact"


def test_back_foot_up_needs_a_held_rise():
    rise = np.zeros(30)
    rise[5] = 0.5  # one frame: a blip
    rise[12:16] = 0.2
    assert sm.back_foot_up(rise, 0) == 12
    assert sm.back_foot_up(rise, 14) is None


def test_most_closed_is_the_largest_turn_in_the_window():
    turn = np.array([10, 50, 95, 110, 80, 20, 120.0])
    assert sm.most_closed(turn, 0, 5) == 3


def test_timing_measures_on_the_synthetic_serve():
    k = synthetic_serve()
    reading = uo.ServeReading(id="s", pro="P", match="m", pitch=0.0, handedness="right", serve_number=1,
                              phases=uo.serve_events(k))
    motion = sm.us_open_motion(k, reading)
    timing = motion.timing
    fps = uo.FPS
    assert timing["leg drive start, before contact"] == pytest.approx((CONTACT - TROPHY) / fps)
    assert timing["release to trophy_pose"] == pytest.approx((TROPHY - reading.phases["release"]) / fps)
    assert timing["release to contact"] == pytest.approx((CONTACT - reading.phases["release"]) / fps)
    # The synthetic hips never turn and its ankles never rise.
    assert "back foot up, before contact (negative: after)" not in timing
    assert set(motion.trajectories) == {f"3d:{n}" for n in sm.FEATURES_3D} | {f"2d:{n}" for n in sm.FEATURES_2D}
    knee = motion.trajectories["3d:front knee angle"]
    assert np.nanargmin(knee) == sm.point_of("trophy_pose")


def test_icc_is_high_when_pros_differ_and_serves_repeat():
    rng = np.random.default_rng(0)
    steady = [list(m + rng.normal(0, 1, 30)) for m in (0, 10, 20, 30)]
    noisy = [list(rng.normal(0, 10, 30)) for _ in range(4)]
    assert sm.icc(steady) > 0.95
    assert sm.icc(noisy) < 0.1
    assert sm.within_pro_sd(steady) == pytest.approx(1.0, abs=0.15)


def test_leave_one_out_accuracy_finds_separated_pros_and_not_mixed_ones():
    rng = np.random.default_rng(1)
    labels = [p for p in "ABC" for _ in range(20)]
    centers = {"A": 0.0, "B": 5.0, "C": 10.0}
    separated = np.array([[centers[p] + rng.normal(0, 0.5), rng.normal()] for p in labels])
    mixed = rng.normal(0, 1, (60, 2))
    assert sm.leave_one_out_accuracy(separated, labels) == 1.0
    assert sm.leave_one_out_accuracy(mixed, labels) < 0.6
    # A serve whose only point is blank is matched on what it has.
    separated[0, 0] = np.nan
    assert sm.leave_one_out_accuracy(separated, labels) > 0.9


def test_trajectory_gap_ignores_points_few_serves_cover():
    a = np.zeros((10, 4))
    b = np.ones((10, 4))
    b[:, 0] = 5.0
    b[3:, 0] = np.nan  # only three serves cover point 0
    g = sm.trajectory_gap(a, b)
    assert g["rms_gap"] == pytest.approx(1.0)
    assert g["max_gap"] == pytest.approx(-1.0)
    assert g["spread"] == pytest.approx(0.0)
