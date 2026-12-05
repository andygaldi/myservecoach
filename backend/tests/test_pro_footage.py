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


# --- P7h piece 2: rules re-set to the pros' spread ---
# Intent: the captain's P7e-review words (ranges come from pros, not one coach) and the approved
# P7h plan: every labeled and held-out pro serve passes the rules, each range is at least as wide
# as the measuring error, and a rule with too few pro serves is not re-fitted.

from app.engine.context import ServeContext  # noqa: E402
from app.engine.rules import RULES_BY_ID, evaluate_rules  # noqa: E402
from app.models import Detection, Frame, ServePhase  # noqa: E402
from tools.analyze_angles import fit_pro_range, measure_fixtures, one_frame_error_p90, rule_metrics  # noqa: E402

# Rules whose range comes from the pro fit: at least 10 fitted serves read them. The ball rules
# (1 pro serve with a ball found) and racket depth (3) are only converted to torso lengths.
_FITTED = [
    "behind_server_release_toss_arm_straight",
    "behind_server_release_toss_hand_eye_height",
    "behind_server_trophy_toss_arm_straight",
    "behind_server_trophy_toss_arm_vertical",
    "behind_server_trophy_hitting_elbow_torso",
    "behind_server_contact_shoulder_angle",
    "behind_server_contact_left_hip_angle",
]


@functools.cache
def _detections(serve_id: str) -> list[list[Detection]]:
    import gzip

    with gzip.open(DETECTIONS / f"{serve_id}.json.gz", "rt") as f:
        return [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]


def _fired_at_labels(serve: dict) -> set[str]:
    frames, dets = _frames(serve["id"]), _detections(serve["id"])
    by_phase: dict[ServePhase, Frame] = {}
    det_by_phase = {}
    for phase in PHASES:
        i = min(range(len(frames)), key=lambda k: abs(frames[k].timestamp - serve["phases"][phase]))
        by_phase[ServePhase(phase)], det_by_phase[ServePhase(phase)] = frames[i], dets[i]
    return {c.rule_id for c in evaluate_rules(by_phase, det_by_phase, view=ServeContext(view="behind_server").view)}


@pytest.mark.parametrize("serve_id", _ids())
def test_every_labeled_and_held_out_pro_serve_passes_every_fitted_behind_server_rule(serve_id):
    serve = next(s for s in _labels()["serves"] if s["id"] == serve_id)
    # Toss left/right is the captain's literal nose-to-hitting-shoulder span (P7e), flagged on
    # purpose and not fitted to pros; the one pro serve with a ball found does fire it.
    assert _fired_at_labels(serve) <= {"behind_server_racket_drop_ball_left_right"}


def test_each_fitted_range_is_at_least_as_wide_as_its_measuring_error():
    metrics = {m.id: m for m in rule_metrics("behind_server")}
    measured = measure_fixtures(_labels(), FIXTURES, DETECTIONS, [metrics[i] for i in _FITTED])
    for rule_id in _FITTED:
        rule = RULES_BY_ID[rule_id]
        errors = [r[rule_id]["error"] for serves in measured.values() for r in serves.values() if rule_id in r]
        if rule.comparison == "range":
            assert rule.threshold_max - rule.threshold_min >= one_frame_error_p90(errors), rule_id


def test_fit_pro_range_widens_the_spread_by_the_ninetieth_percentile_error():
    # Typed example: spread 100..120, errors 1..10 so the 90th percentile is 9.1.
    errors = [float(e) for e in range(1, 11)]
    assert one_frame_error_p90(errors) == pytest.approx(9.1)
    assert fit_pro_range([100.0, 120.0, 110.0], [105.0], errors) == pytest.approx((90.9, 129.1))
    assert fit_pro_range([100.0, 120.0], [], errors, ceiling=125.0) == pytest.approx((90.9, 125.0))


def test_fit_pro_range_widens_to_the_largest_error_when_a_held_out_serve_falls_outside():
    errors = [float(e) for e in range(1, 11)]
    # 128 is inside 90.9..129.1; 130 is outside it, so the margin becomes the largest error (10).
    assert fit_pro_range([100.0, 120.0], [128.0], errors) == pytest.approx((90.9, 129.1))
    assert fit_pro_range([100.0, 120.0], [130.0], errors) == pytest.approx((90.0, 130.0))
