"""P7h piece 1: pro serve footage, hand-labeled phases and the measuring tool.

Intent: the approved P7h plan (phases/2026-12-04-p7h-rule-calibration-pro-footage): committed
fixtures for pro serves filmed from behind the server, hand-labeled phases, left-handers
mirrored so the pose model reads them right-handed, and an extended tools/analyze_angles.py.
"""

import functools
import json
from pathlib import Path

import pytest

from app.engine.rules import compute_metric_value
from tools.analyze_angles import _CANDIDATE_METRICS, _NEW_CHECK_CANDIDATES, measure_serve_fixture, torso_length
from tools.left_right_check import check_left_right, load_fixture

ROOT = Path(__file__).parent
FIXTURES = ROOT / "fixtures" / "pro_serves"
DETECTIONS = ROOT / "fixtures" / "pro_serves_detections"
LABELS = ROOT.parent / "tools" / "pro_phase_labels.json"
PHASES = ["release", "trophy_pose", "racket_drop", "contact"]


@functools.cache
def _labels() -> dict:
    return json.loads(LABELS.read_text())


@functools.cache
def _frames(serve_id: str):
    return load_fixture(FIXTURES / f"{serve_id}.json.gz")


def _ids() -> list[str]:
    return [s["id"] for s in _labels()["serves"]]


def test_every_label_has_a_keypoint_and_detection_fixture_and_nothing_else():
    ids = set(_ids())
    assert {p.name.removesuffix(".json.gz") for p in FIXTURES.glob("*.json.gz")} == ids
    assert {p.name.removesuffix(".json.gz") for p in DETECTIONS.glob("*.json.gz")} == ids


@pytest.mark.parametrize("serve_id", _ids())
def test_labels_fall_inside_the_fixture_window_in_serve_order(serve_id):
    serve = next(s for s in _labels()["serves"] if s["id"] == serve_id)
    times = [serve["phases"][p] for p in PHASES]
    assert times == sorted(times)
    frames = _frames(serve_id)
    assert frames[0].timestamp <= times[0] and times[-1] <= frames[-1].timestamp


def test_two_serves_per_pro_are_held_out_and_counts_per_pro_are_recorded():
    by_pro: dict[str, list[dict]] = {}
    for s in _labels()["serves"]:
        by_pro.setdefault(s["pro"], []).append(s)
    assert {pro: len(v) for pro, v in by_pro.items()} == {"Carlos Alcaraz": 9, "Ben Shelton": 11}
    assert all(sum(s["held_out"] for s in v) == 2 for v in by_pro.values())


@pytest.mark.parametrize("serve_id", _ids())
def test_every_fixture_reads_right_handed_toss_wrist_before_hitting_wrist(serve_id):
    # Shelton is left-handed; his frames were mirrored before pose estimation, so the same
    # right-handed check must pass for him as for the right-handed pros.
    assert check_left_right(_frames(serve_id)).passed


def test_mirrored_flag_marks_exactly_the_left_hander():
    assert {s["pro"]: s["mirrored"] for s in _labels()["serves"]} == {"Carlos Alcaraz": False, "Ben Shelton": True}


def test_measuring_reads_the_label_frame_and_one_frame_error_is_the_neighbour_change():
    metric = next(m for m in _CANDIDATE_METRICS if m.id == "trophy_toss_arm_straight")
    sides_seen = set()
    for serve in _labels()["serves"]:
        frames = _frames(serve["id"])
        got = measure_serve_fixture(frames, [[] for _ in frames], serve["phases"], [metric])[metric.id]
        target = serve["phases"]["trophy_pose"]
        i = min(range(len(frames)), key=lambda k: abs(frames[k].timestamp - target))
        read = lambda k: compute_metric_value(frames[k], metric.metric, metric.joints)  # noqa: E731
        before, after = abs(read(i - 1) - read(i)), abs(read(i + 1) - read(i))
        assert got["value"] == read(i)
        assert got["error"] == max(before, after)
        assert got["torso"] is None  # an angle has no torso-length form
        sides_seen.add("before" if before > after else "after")
    assert sides_seen == {"before", "after"}  # the labeled serves exercise both neighbours


def test_torso_length_form_divides_length_metrics_and_new_check_candidates_are_measured():
    serve = next(s for s in _labels()["serves"] if s["id"] == "shelton_behind_dec25_00296")
    frames = _frames(serve["id"])
    got = measure_serve_fixture(frames, [[] for _ in frames], serve["phases"], _NEW_CHECK_CANDIDATES)
    assert set(got) == {"candidate_trophy_chest_up_from_behind", "candidate_racket_drop_hitting_wrist_below_shoulder"}
    wrist = got["candidate_racket_drop_hitting_wrist_below_shoulder"]
    i = min(range(len(frames)), key=lambda k: abs(frames[k].timestamp - serve["phases"]["racket_drop"]))
    assert wrist["torso"] == pytest.approx(wrist["value"] / torso_length(frames[i]))
