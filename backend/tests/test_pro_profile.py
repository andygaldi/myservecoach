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


def _view(pid: str, profiles: dict | None = None) -> dict:
    return (profiles or _profiles())[pid]["views"]["behind_server"]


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


def _body(scale: float) -> object:
    """Hips at y 0.3 and shoulders at y 0.3 + 0.4 * scale, so one torso is 0.4 * scale tall. The
    wrist sits 0.6 * scale above the hips and 0.1 * scale of image width to the side."""
    top = 0.3 + 0.4 * scale
    return make_frame({
        "left_hip": kp(0.3, 0.4), "right_hip": kp(0.3, 0.6),
        "left_shoulder": kp(top, 0.4), "right_shoulder": kp(top, 0.6),
        "left_wrist": kp(0.3 + 0.6 * scale, 0.5 + 0.1 * scale),
    })


def test_skeleton_is_relative_to_mid_hip_in_torso_units_whatever_the_distance_to_camera():
    # Torso 0.4 tall at scale 1. y: 0.6 / 0.4 = 1.5 torsos. x: 0.1 of width is 0.1 * 0.5625 of
    # height (the frame's 720 / 1280 aspect), over the torso 0.4: 0.140625.
    for scale in (1.0, 0.5):
        sk = median_skeleton([([_body(scale)] * 3, 0.0)] * 5)
        assert sk["joints"]["left_wrist"] == pytest.approx([0.1406, 1.5], abs=1e-4), scale
        assert sk["joints"]["left_hip"][1] == 0.0


def test_skeleton_joints_need_five_serves():
    assert median_skeleton([([_body(1.0)], 0.0)] * 4)["joints"] == {}


def test_profiles_for_the_two_pros_carry_identity_and_footage_dates_without_sources():
    alcaraz, shelton = _profiles()["carlos_alcaraz"], _profiles()["ben_shelton"]
    assert (alcaraz["name"], alcaraz["source_handedness"], alcaraz["mirrored"]) == ("Carlos Alcaraz", "right", False)
    assert (shelton["name"], shelton["source_handedness"], shelton["mirrored"]) == ("Ben Shelton", "left", True)
    assert _view("carlos_alcaraz")["footage_dates"] == ["2026-03-07"]
    assert _view("ben_shelton")["footage_dates"] == ["2025-12"]
    text = json.dumps(_profiles())
    assert "http" not in text and "youtube" not in text and ".mp4" not in text


def test_two_serves_per_pro_are_held_out_of_every_fit():
    assert [(_view(p)["serves_fitted"], _view(p)["serves_held_out"]) for p in ("carlos_alcaraz", "ben_shelton")] == [(7, 2), (9, 2)]
    # Removing the held-out serves from the labels changes nothing: they shape no median, spread,
    # measuring error, band or skeleton point.
    without = {**_labels(), "serves": [s for s in _labels()["serves"] if not s.get("held_out")]}
    rebuilt = build_profiles(without, DEFAULT_FIXTURES, DEFAULT_DETECTIONS, "behind_server")
    for pid in rebuilt:
        a, b = _view(pid), _view(pid, rebuilt)
        assert (a["rules"], a["skeleton"]) == (b["rules"], b["skeleton"]), pid
    # Counting them as fitted does change the sample size, so the comparison above can fail.
    every = {**_labels(), "serves": [{**s, "held_out": False} for s in _labels()["serves"]]}
    rid = "behind_server_trophy_toss_arm_vertical"
    assert build_profiles(every, DEFAULT_FIXTURES, DEFAULT_DETECTIONS, "behind_server")["carlos_alcaraz"]["views"]["behind_server"]["rules"][rid]["n"] == 9


INCLUDED = {
    "behind_server_release_toss_arm_straight", "behind_server_release_toss_hand_eye_height",
    "behind_server_trophy_toss_arm_straight", "behind_server_trophy_toss_arm_vertical",
    "behind_server_trophy_hitting_elbow_torso", "behind_server_contact_shoulder_angle",
    "behind_server_contact_left_hip_angle",
}


def test_each_pro_has_bands_for_exactly_the_seven_checkpoints_that_need_no_ball():
    for pid in _profiles():
        assert {r for r, e in _view(pid)["rules"].items() if e["included"]} == INCLUDED, pid


def test_every_written_band_covers_its_measuring_error():
    for pid in _profiles():
        for rid, entry in _view(pid)["rules"].items():
            low, high = entry["match_band"]
            if entry["metric"] in ("angle", "angle_from_vertical"):
                # An unsigned angle cannot pass 0 or 180, so the band may stop there.
                assert high - entry["median"] >= min(entry["error"], 180 - entry["median"]) - 1e-3, rid
                assert entry["median"] - low >= min(entry["error"], entry["median"]) - 1e-3, rid
            else:
                assert high - entry["median"] >= entry["error"] - 1e-3, rid
                assert entry["median"] - low >= entry["error"] - 1e-3, rid


def test_skeleton_has_every_phase_with_the_core_joints():
    for pid in _profiles():
        skeleton = _view(pid)["skeleton"]
        assert set(skeleton) == {"release", "trophy_pose", "racket_drop", "contact"}
        for sk in skeleton.values():
            assert {"nose", "left_shoulder", "right_shoulder", "left_hip", "right_hip", "right_wrist"} <= set(sk["joints"])


def _synthetic(medians_b: list[float]) -> dict:
    """Two pros with the same match half-width of 1 and included rules r0..; the first pro's
    medians are all 0, the second's are `medians_b`."""
    def pro(name: str, medians: list[float]) -> dict:
        rules = {
            f"r{i}": {"phase": "release", "metric": "angle", "n": 7, "median": m, "spread": 1.0, "error": 0.5,
                      "match_band": [m - 1, m + 1], "close_band": [m - 2, m + 2], "included": True}
            for i, m in enumerate(medians)
        }
        return {"name": name, "views": {"behind_server": {"serves_fitted": 7, "serves_held_out": 2, "rules": rules}}}
    return {"a": pro("A", [0.0] * len(medians_b)), "b": pro("B", medians_b)}


def test_step_zero_gate_continues_at_exactly_two_separating_checkpoints_and_stops_at_one():
    # A median 3 away lies outside the other pro's match band (half-width 1); 0.5 away lies inside it.
    two = step_zero_report(_synthetic([3.0, 3.0, 0.5, 0.5]))
    one = step_zero_report(_synthetic([3.0, 0.5, 0.5, 0.5]))
    none = step_zero_report(_synthetic([0.5, 0.5]))
    assert (two[1], one[1], none[1]) == (True, False, False)
    assert "CONTINUE" in two[0] and "STOP" in one[0] and "STOP" in none[0]
    assert "2 of 4 included" in two[0]


def test_the_real_pros_separate_on_toss_arm_from_vertical_at_trophy_pose():
    text, _ = step_zero_report(_profiles())
    row = next(line for line in text.splitlines() if "trophy_toss_arm_vertical" in line)
    assert row.split("|")[-3].strip() == "yes"


def test_the_committed_profiles_are_what_the_tool_builds_from_the_committed_fixtures():
    for pid, built in _profiles().items():
        committed = json.loads((DEFAULT_OUT / f"{pid}.json").read_text())
        # Other views may be merged into the file later; only behind_server is built here.
        assert {k: v for k, v in committed.items() if k != "views"} == {k: v for k, v in built.items() if k != "views"}
        # Movement curves are built by pro_movement.py and tested in test_pro_movement.py.
        committed_view = {k: v for k, v in committed["views"]["behind_server"].items() if k != "movement"}
        assert committed_view == json.loads(json.dumps(built["views"]["behind_server"]))


def test_the_tool_writes_one_file_per_pro(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pro_profile.py", "--out-dir", str(tmp_path)])
    pro_profile.main()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ben_shelton.json", "carlos_alcaraz.json"]


def test_a_run_for_one_view_leaves_the_other_views_numbers_in_the_file(tmp_path, monkeypatch):
    (tmp_path / "ben_shelton.json").write_text(json.dumps({"views": {"open_side": {"marker": 1}}}))
    monkeypatch.setattr(sys, "argv", ["pro_profile.py", "--out-dir", str(tmp_path)])
    pro_profile.main()
    written = json.loads((tmp_path / "ben_shelton.json").read_text())
    assert written["views"]["open_side"] == {"marker": 1}
    assert written["views"]["behind_server"]["serves_fitted"] == 9


def test_a_positions_run_leaves_the_views_movement_curves_in_the_file(tmp_path, monkeypatch):
    # P7i part 6a: movement is built by pro_movement.py; rebuilding positions must not erase it.
    (tmp_path / "ben_shelton.json").write_text(json.dumps({"views": {"behind_server": {"movement": {"marker": 1}}}}))
    monkeypatch.setattr(sys, "argv", ["pro_profile.py", "--out-dir", str(tmp_path)])
    pro_profile.main()
    assert json.loads((tmp_path / "ben_shelton.json").read_text())["views"]["behind_server"]["movement"] == {"marker": 1}
