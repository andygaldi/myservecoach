"""P7i part 2: pro profiles built from the committed pro-serve fixtures.

Intent: the approved P7i plan (phases/2026-12-11-p7i-mimic-a-pro) and the task's words: profiles in
backend/pros/<pro_id>.json with name, source handedness, mirrored flag, footage dates, per rule the
sample size, median, spread, match band, close band and included flag, a median skeleton per phase
in torso units, two serves per pro held out, bands never narrower than the measuring error, a
step-zero report that stops when fewer than 2 checkpoints separate the pros, numbers only.
"""

import functools
import json
import sys
from pathlib import Path

import pytest

from conftest import make_frame, kp
from tools import pro_profile
from tools.pro_profile import (
    DEFAULT_DETECTIONS, DEFAULT_FIXTURES, DEFAULT_LABELS, DEFAULT_OUT,
    build_profiles, grade, make_bands, median_skeleton, step_zero_report,
)


@functools.cache
def _labels() -> dict:
    return json.loads(DEFAULT_LABELS.read_text())


@functools.cache
def _profiles() -> dict:
    return build_profiles(_labels(), DEFAULT_FIXTURES, DEFAULT_DETECTIONS, "behind_server")


def test_a_band_is_never_narrower_than_the_measuring_error():
    # Five identical readings: no spread at all. The band is the 3-degree one-frame error wide.
    bands = make_bands([100.0] * 5, [3.0, 3.0, 3.0], "angle")
    assert bands["spread"] == 0.0
    assert bands["match_band"] == [97.0, 103.0]
    assert bands["close_band"] == [94.0, 106.0]


def test_a_wide_spread_sets_the_band_when_it_exceeds_the_error():
    bands = make_bands([10.0, 20.0, 30.0, 40.0, 50.0], [1.0, 1.0], "y_diff_torso")
    assert bands["median"] == 30.0
    assert bands["spread"] == pytest.approx(15.8114, abs=1e-4)
    assert bands["match_band"] == pytest.approx([14.1886, 45.8114], abs=1e-4)


def test_angle_bands_stay_within_zero_and_180_but_distances_do_not():
    assert make_bands([178.0] * 5, [4.0], "angle")["close_band"] == [170.0, 180.0]
    assert make_bands([-0.5] * 5, [0.2], "y_diff_torso")["close_band"] == [-0.9, -0.1]


def test_a_rule_needs_five_fitted_serves_to_be_included():
    assert not make_bands([1.0, 2.0, 3.0, 4.0], [0.1], "angle")["included"]
    assert make_bands([1.0, 2.0, 3.0, 4.0, 5.0], [0.1], "angle")["included"]


def test_grade_is_match_inside_the_match_band_close_inside_the_close_band_else_off():
    entry = {"match_band": [97.0, 103.0], "close_band": [94.0, 106.0]}
    assert [grade(v, entry) for v in (97.0, 103.0, 94.5, 105.9, 93.0, 107.0)] == [
        "match", "match", "close", "close", "off", "off",
    ]


def _body(scale: float, wrist_x: float = 0.5) -> object:
    """Hips at y 0.3 and shoulders at y 0.3 + 0.4 * scale, so one torso is 0.4 * scale tall."""
    top = 0.3 + 0.4 * scale
    return make_frame({
        "left_hip": kp(0.3, 0.4), "right_hip": kp(0.3, 0.6),
        "left_shoulder": kp(top, 0.4), "right_shoulder": kp(top, 0.6),
        "left_wrist": kp(0.3 + 0.6 * scale, wrist_x),
    })


def test_skeleton_is_relative_to_mid_hip_in_torso_units_whatever_the_distance_to_camera():
    near, far = [_body(2.0)] * 5, [_body(1.0)] * 5
    # The wrist hangs 0.6 above the hips and the torso is 0.4 tall at scale 1: 1.5 torso lengths.
    for frames in (near, far):
        sk = median_skeleton([(frames, 0.0)] * 5)
        assert sk["joints"]["left_wrist"] == [0.0, 1.5]
        assert sk["joints"]["left_hip"][1] == 0.0


def test_skeleton_joints_need_five_serves():
    assert median_skeleton([([_body(1.0)], 0.0)] * 4)["joints"] == {}


def test_profiles_for_the_two_pros_carry_identity_and_footage_dates_without_sources():
    alcaraz, shelton = _profiles()["carlos_alcaraz"], _profiles()["ben_shelton"]
    assert (alcaraz["name"], alcaraz["source_handedness"], alcaraz["mirrored"]) == ("Carlos Alcaraz", "right", False)
    assert (shelton["name"], shelton["source_handedness"], shelton["mirrored"]) == ("Ben Shelton", "left", True)
    assert alcaraz["footage_dates"] == ["2026-03-07"] and shelton["footage_dates"] == ["2025-12"]
    text = json.dumps(_profiles())
    assert "http" not in text and "youtube" not in text and ".mp4" not in text


def test_two_serves_per_pro_are_held_out_of_every_fit():
    assert [(p["serves_fitted"], p["serves_held_out"]) for p in (_profiles()["carlos_alcaraz"], _profiles()["ben_shelton"])] == [(7, 2), (9, 2)]
    every_serve = {**_labels(), "serves": [{**s, "held_out": False} for s in _labels()["serves"]]}
    everything = build_profiles(every_serve, DEFAULT_FIXTURES, DEFAULT_DETECTIONS, "behind_server")
    rid = "behind_server_trophy_toss_arm_vertical"
    assert _profiles()["carlos_alcaraz"]["rules"][rid]["n"] == 7
    assert everything["carlos_alcaraz"]["rules"][rid]["n"] == 9


def test_every_written_band_covers_its_measuring_error_and_ball_rules_are_not_given_one():
    for profile in _profiles().values():
        for rid, entry in profile["rules"].items():
            low, high = entry["match_band"]
            assert high - entry["median"] >= min(entry["error"], 180 - entry["median"]) - 1e-3, rid
            assert entry["median"] - low >= min(entry["error"], entry["median"]) - 1e-3, rid
            assert entry["included"] == (entry["n"] >= 5), rid
        assert not any(r["included"] for rid, r in profile["rules"].items() if "ball" in rid)


def test_skeleton_has_every_phase_with_the_core_joints():
    for profile in _profiles().values():
        assert set(profile["skeleton"]) == {"release", "trophy_pose", "racket_drop", "contact"}
        for sk in profile["skeleton"].values():
            assert {"nose", "left_shoulder", "right_shoulder", "left_hip", "right_hip", "right_wrist"} <= set(sk["joints"])


def test_step_zero_continues_when_two_checkpoints_separate_and_stops_when_none_do():
    text, ok = step_zero_report(_profiles())
    assert ok and "CONTINUE" in text and "trophy_toss_arm_vertical" in text
    same = json.loads(json.dumps(_profiles()))
    same["ben_shelton"]["rules"] = same["carlos_alcaraz"]["rules"]
    text, ok = step_zero_report(same)
    assert not ok and "STOP" in text


def test_the_committed_profiles_are_what_the_tool_builds_from_the_committed_fixtures():
    for pid, built in _profiles().items():
        assert json.loads((DEFAULT_OUT / f"{pid}.json").read_text()) == json.loads(json.dumps(built))


def test_the_tool_writes_one_file_per_pro_and_exits_zero_when_the_pros_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pro_profile.py", "--out-dir", str(tmp_path)])
    assert pro_profile.main() == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ben_shelton.json", "carlos_alcaraz.json"]
