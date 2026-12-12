"""Tests for tools/pro_timing_standards.py (P7k part 1). Timing on real labeled serves needs no
dataset; the shipped standards file is read as committed."""

import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.angles import knee_flexion_angle
from tools import pro_timing_standards as pts

STANDARDS = Path(__file__).parent.parent / "pros" / "standards" / "timing.json"


@pytest.fixture(scope="module")
def serves():
    return pts.labeled_serves()


def measured(serves, group_prefix: str):
    """Labeled-event measures of each serve whose id starts with `group_prefix`."""
    return [
        pts.measure_serve(pts.serve_window(s["frames"], s["labels"]), s["labels"])
        for s in serves if s["id"].startswith(group_prefix)
    ]


# --- bands: the ask's 10th to 90th percentile, at least one pose wide ---

def test_band_is_the_10th_to_90th_percentile_of_the_pro_medians():
    medians = [float(i) for i in range(11)]  # 0 to 10: p10 = 1, p90 = 9
    assert pts.band(medians) == {"low": 1.0, "median": 5.0, "high": 9.0}


def test_band_narrower_than_one_pose_is_widened_about_its_middle():
    medians = [0.500, 0.502, 0.504, 0.506, 0.508, 0.510]
    b = pts.band(medians)
    assert b["high"] - b["low"] >= 0.067
    assert (b["low"] + b["high"]) / 2 == pytest.approx(0.505, abs=0.001)


def test_a_wide_floor_widens_a_band_and_leaves_a_wider_one_alone():
    narrow = [0.200, 0.202, 0.204, 0.206, 0.208, 0.210]
    wide = pts.band(narrow, floor=pts.KNEE_PAUSE_BAND_FLOOR)
    assert wide["high"] - wide["low"] >= 0.133
    assert pts.band([float(i) / 10 for i in range(11)], floor=0.133) == {"low": 0.1, "median": 0.5, "high": 0.9}


# --- knee pause: the front knee within 8 degrees of its deepest bend, release - 0.4 s to contact ---

def test_knee_pause_on_the_labeled_serves(serves):
    # P7k part 1b's planning run: medians of 0.133 s over Alcaraz's 9 serves, 0.167 s over Shelton's 11
    # and 0.20 s over the player's 18.
    for prefix, count, median in (("alcaraz_behind", 9, 0.133), ("shelton_behind", 11, 0.167), ("behind_right", 18, 0.20)):
        pauses = [m.values["knee_pause"] for m in measured(serves, prefix)]
        assert len(pauses) == count, prefix
        assert statistics.median(pauses) == pytest.approx(median, abs=0.005), prefix


def test_a_pause_that_runs_into_the_first_pose_of_the_window_is_not_measured(serves):
    # Put the window's start at the deepest bend: the pause began before the window shows.
    s = next(s for s in serves if s["id"].startswith("alcaraz_behind"))
    window = pts.serve_window(s["frames"], s["labels"])
    bottom = min((f for f in window if s["labels"]["release"] <= f.timestamp <= s["labels"]["contact"]
                  and knee_flexion_angle(f, "left") is not None), key=lambda f: knee_flexion_angle(f, "left"))
    release = bottom.timestamp + pts.FEET_LOOKBACK_SECONDS
    assert pts.knee_pause(window, release, s["labels"]["contact"]) is None
    assert pts.knee_pause(window, s["labels"]["release"], s["labels"]["contact"]) is not None


def test_knee_pause_bands_are_two_poses_wide_and_every_serve_of_a_tour_gets_one():
    rows = [
        {"pro": f"p{p}", "tour": "men", "style": style, "values": {"knee_pause": 0.200 + 0.001 * p}}
        for p in range(6) for style in ["pinpoint"] * 10 + ["together from start"] * 10
    ]
    out = pts.build_standards(rows)["standards"]["men"]
    for group in ("pinpoint", "any"):
        b = out[group]["measures"]["knee_pause"]
        assert b["high"] - b["low"] >= 0.133 - 1e-9
    assert out["any"]["serves"] == 120 and out["pinpoint"]["serves"] == 60
    assert set(out["any"]["measures"]) == {"knee_pause"}


# --- back foot arrival: pinpoint means 0.3 s or more before contact ---

def _apart(times, arrives_at):
    """Feet 1 torso apart until `arrives_at`, then 0.2 apart."""
    return np.where(times < arrives_at, 1.0, 0.2)


@pytest.mark.parametrize("before_contact, style", [(0.30, "pinpoint"), (0.40, "pinpoint"), (0.29, "late"), (0.05, "late")])
def test_style_is_pinpoint_from_0_3_s_before_contact(before_contact, style):
    times = np.round(np.arange(0, 2.0, 1 / 60), 4)
    arrival, got = pts.back_foot_arrival(times, _apart(times, 1.5 - before_contact), release=0.6, contact=1.5)
    assert got == style
    assert arrival == pytest.approx(before_contact, abs=1 / 60)


def test_feet_already_together_or_never_together_have_no_arrival():
    times = np.round(np.arange(0, 2.0, 1 / 60), 4)
    assert pts.back_foot_arrival(times, np.full(len(times), 0.1), 0.6, 1.5) == (None, "together from start")
    assert pts.back_foot_arrival(times, np.full(len(times), 1.0), 0.6, 1.5) == (None, "never")


def test_the_players_back_foot_arrives_where_the_planning_run_found_it(serves):
    # MYSE-81 read the 18 labeled behind-server serves: the back foot arrives in 17 (median 0.569 s)
    # and never in 1. Split at 0.3 s before contact, 15 of the 17 are pinpoint and 2 late.
    player = measured(serves, "behind_right")
    styles = [m.style for m in player]
    assert (styles.count("pinpoint"), styles.count("late"), styles.count("never")) == (15, 2, 1)
    assert statistics.median(m.values["back_foot_arrival"] for m in player if "back_foot_arrival" in m.values) == pytest.approx(0.569, abs=0.01)


def test_pro_fixtures_gather_as_the_planning_run_found(serves):
    # MYSE-81: Alcaraz's 9 serves 7 pinpoint and 2 together from start, median 0.500 s;
    # Shelton's 11 serves 8 pinpoint and 3 together from start.
    alcaraz, shelton = measured(serves, "alcaraz_behind"), measured(serves, "shelton_behind")
    assert [m.style for m in alcaraz].count("pinpoint") == 7 and [m.style for m in alcaraz].count("together from start") == 2
    assert [m.style for m in shelton].count("pinpoint") == 8 and [m.style for m in shelton].count("together from start") == 3
    assert statistics.median(m.values["back_foot_arrival"] for m in alcaraz if "back_foot_arrival" in m.values) == pytest.approx(0.500, abs=0.01)


def test_shoulder_timing_on_labeled_pro_serves(serves):
    # MYSE-81's medians on the same serves: shoulders start 0.273 s (Alcaraz) and 0.372 s (Shelton)
    # before contact; shoulders start minus leg drive start 0.067 s and 0.028 s.
    for prefix, before, minus_legs in (("alcaraz_behind", 0.273, 0.067), ("shelton_behind", 0.372, 0.028)):
        ms = measured(serves, prefix)
        assert statistics.median(m.values["shoulders_start_before_contact"] for m in ms) == pytest.approx(before, abs=0.01)
        assert statistics.median(m.values["shoulders_start_minus_leg_drive"] for m in ms) == pytest.approx(minus_legs, abs=0.01)


# --- events placed from the body ---

def test_body_placed_events_land_near_the_hand_labels(serves):
    # The labels' own tolerances (pro_phase_labels.json) bound contact and trophy pose; release is
    # looser on 2D keypoints, so it is held to the plan's 0.2 s.
    labels = json.loads((Path(__file__).parent.parent / "tools/pro_phase_labels.json").read_text())["tolerances"]
    for s in serves:
        placed = pts.body_events_2d(pts.serve_window(s["frames"], s["labels"]))
        assert abs(placed["contact"] - s["labels"]["contact"]) <= labels["contact"], s["id"]
        assert abs(placed["trophy_pose"] - s["labels"]["trophy_pose"]) <= labels["trophy_pose"], s["id"]
        assert abs(placed["release"] - s["labels"]["release"]) <= 0.2, s["id"]


# --- the standards builder ---

def _rows(tour, style, pros, serves_each, value_of):
    return [
        {"pro": f"{tour}{style}{p}", "tour": tour, "style": style, "values": {"release_to_contact": value_of(p), "back_foot_arrival": 0.5}}
        for p in range(pros) for _ in range(serves_each)
    ]


def test_standards_take_pro_medians_split_by_tour_and_style_and_skip_thin_groups():
    rows = (
        _rows("men", "pinpoint", 6, 10, lambda p: 0.80 + 0.04 * p)       # pros 0.80 to 1.00
        + _rows("men", "pinpoint", 1, 9, lambda p: 5.0)                  # nine serves: not a pro of the group
        + _rows("women", "pinpoint", 5, 12, lambda p: 1.0 + 0.02 * p)
        + _rows("women", "late", 2, 10, lambda p: 1.0)                   # two pros: no band
        + [{"pro": "x", "tour": "men", "style": "together from start", "values": {}}] * 3
    )
    out = pts.build_standards(rows)
    men = out["standards"]["men"]["pinpoint"]
    assert (men["serves"], men["pros"]) == (69, 6)
    # p10 and p90 of 0.80, 0.84, 0.88, 0.92, 0.96, 1.00 are 0.82 and 0.98
    assert men["measures"]["release_to_contact"] == {"low": 0.82, "median": 0.9, "high": 0.98, "pros": 6}
    assert out["standards"]["women"]["late"] == {"serves": 20, "pros": 2, "measures": {}}
    assert out["standards"]["men"]["late"]["pros"] == 0
    assert out["left_out"]["together from start"] == 3


# --- the shipped file ---

def test_shipped_standards_credit_the_authors_and_hold_numbers_wide_enough():
    data = json.loads(STANDARDS.read_text())
    assert data["credit"]["license"] == "CC BY 4.0"
    assert "University of Virginia" in data["credit"]["authors"]
    groups = [data["standards"][t][s] for t in pts.TOURS for s in (*pts.STYLES, pts.ANY_STYLE)]
    for g in groups:
        for name, b in g["measures"].items():
            assert name in pts.MEASURES
            assert b["low"] <= b["median"] <= b["high"]
            assert b["high"] - b["low"] >= pts.BAND_FLOORS.get(name, pts.POSE_SECONDS) - 1e-9, name
            assert all(math.isfinite(v) for v in b.values())
    # MYSE-81 measured 69 pinpoint pros with 10 or more serves: 28 men and 41 women.
    assert (data["standards"]["men"]["pinpoint"]["pros"], data["standards"]["women"]["pinpoint"]["pros"]) == (28, 41)
    assert all(set(data["standards"][t]["pinpoint"]["measures"]) == set(pts.MEASURES) for t in pts.TOURS)


def test_shipped_knee_pause_bands_are_the_planning_runs():
    # P7k part 1b: 10th to 90th percentile of pro medians at 15 poses a second, at least 0.133 s wide.
    # The women's band is the planning run's 0.080-0.200 widened to the floor.
    std = json.loads(STANDARDS.read_text())["standards"]
    got = {(t, s): std[t][s]["measures"].get("knee_pause") for t in pts.TOURS for s in (*pts.STYLES, "any")}
    assert (got["men", "any"]["low"], got["men", "any"]["high"], got["men", "any"]["pros"]) == (0.133, 0.267, 44)
    assert (got["men", "pinpoint"]["low"], got["men", "pinpoint"]["high"]) == (0.133, 0.287)
    assert (got["men", "late"]["low"], got["men", "late"]["high"]) == (0.133, 0.334)
    assert got["women", "any"]["pros"] == 43 and got["women", "any"]["high"] == pytest.approx(0.204, abs=0.005)
    assert got["women", "late"] is None
