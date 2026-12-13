"""P7i part 7: US Open pros in the Mimic picker, from the toss release on.

Intent: the task's words. Profiles for pros with 30 or more grade-3 serves, built with part 6a's
events and features on the dataset's levelled behind-the-server projection, left-handers
mirrored; positions from the 5 of 7 checkpoints that agreed with court-level clips for Alcaraz in
MYSE-74; no start stretch, so only trophy pose to contact and release-bounded comparisons; numbers
credited to the dataset's authors under CC BY 4.0.

The tool runs on skeletons built like tests/test_us_open_serves.py's, because the dataset's files
are git-ignored; the engine is exercised with the shipped profiles and the committed pro serves.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine import movement as mv
from app.engine import pros
from tests.test_pro_movement import ALCARAZ_HELD, _analyze, _body
from tests.test_us_open_serves import J, _write_dataset, synthetic_serve
from tools import us_open_pros as up
from tools import us_open_serves as u
from tools.pro_profile import PHASES

SYNTHETIC_PITCH = 0.0


def _dataset_profiles() -> dict[str, dict]:
    return {pid: p for pid, p in pros.PROFILES.items() if "credit" in p}


def _run(tmp_path: Path, serves: dict, out_dir: Path | None = None, min_serves: int = up.MIN_PRO_SERVES):
    (tmp_path / "data").mkdir(parents=True)
    data = _write_dataset(tmp_path / "data", serves)
    out = out_dir or tmp_path / "out"
    text, written = up.run(data, out, SYNTHETIC_PITCH, min_serves)
    return text, written, out


def _bend_seen_from_behind() -> np.ndarray:
    """test_us_open_serves' serve with the front knee's forward bend also pushing the knee sideways,
    so the bend shows on the behind-the-server image and the movement layer can place trophy pose."""
    k = synthetic_serve()
    k[:, J["left_knee"], 0] -= k[:, J["left_knee"], 1] - k[0, J["left_knee"], 1]
    return k


def _pro_serves(name: str, count: int, serve: np.ndarray | None = None, odd: np.ndarray | None = None) -> dict:
    """`count` serves of one pro; every HELD_OUT_EVERY-th (the held-out ones) is `odd` when given."""
    k = _bend_seen_from_behind() if serve is None else serve
    return {
        f"{name[:3].lower()}{i:03d}.npy": (name, odd if odd is not None and i % up.HELD_OUT_EVERY == up.HELD_OUT_EVERY - 1 else k)
        for i in range(count)
    }


# ---------------------------------------------------------------------------
# The tool
# ---------------------------------------------------------------------------

def test_a_pro_needs_thirty_grade_3_serves_that_read_cleanly(tmp_path):
    k = _bend_seen_from_behind()
    swapped = k[:, u._MIRRORED_ORDER]  # arm labels swapped, body unmoved: left out, so it cannot count
    serves = _pro_serves("Enough", 30) | _pro_serves("Almost", 29)
    serves["alm999.npy"] = ("Almost", swapped)

    text, written, out = _run(tmp_path, serves)

    assert written == ["enough"] and [p.name for p in out.glob("*.json")] == ["enough.json"]
    assert "Almost (29)" in text


def test_a_profile_has_the_five_agreed_checkpoints_and_no_start_stretch(tmp_path):
    _, _, out = _run(tmp_path, _pro_serves("Pro A", 30))
    profile = json.loads((out / "pro_a.json").read_text())
    view = profile["views"]["behind_server"]

    assert list(profile["views"]) == ["behind_server"]
    assert set(view["rules"]) == set(up.AGREED_RULES) and len(up.AGREED_RULES) == 5
    assert not {"behind_server_trophy_hitting_elbow_torso", "behind_server_contact_left_hip_angle"} & set(view["rules"])
    assert all(entry["included"] for entry in view["rules"].values())
    assert set(view["movement"]["stretches"]) == set(mv.RELEASE_STRETCHES)
    assert "start_to_trophy_pose" not in view["movement"]["stretches"]
    assert set(view["skeleton"]) <= set(PHASES)
    assert view["movement"]["timing"][mv.TIMING_FEATURE]["n"] == 24


def test_a_profile_credits_the_datasets_authors_under_cc_by_4(tmp_path):
    _, _, out = _run(tmp_path, _pro_serves("Pro A", 30))
    credit = json.loads((out / "pro_a.json").read_text())["credit"]

    assert credit["authors"] == "Wang et al., University of Virginia"
    assert credit["license"] == "CC BY 4.0"
    assert credit["url"] == "https://github.com/jasnwag/tennis_serve_dataset"


def test_every_fifth_serve_is_held_out_and_shapes_no_number(tmp_path):
    k = _bend_seen_from_behind()
    # A held-out serve with the toss arm pulled sideways reads differently at every checkpoint.
    odd = k.copy()
    odd[:, J["left_wrist"], 0] += 0.3
    plain = json.loads(_run(tmp_path / "a", _pro_serves("Pro A", 30))[2].joinpath("pro_a.json").read_text())
    with_odd = json.loads(_run(tmp_path / "b", _pro_serves("Pro A", 30, odd=odd))[2].joinpath("pro_a.json").read_text())

    view = with_odd["views"]["behind_server"]
    assert (view["serves_fitted"], view["serves_held_out"]) == (24, 6)
    assert view == plain["views"]["behind_server"]  # nothing a held-out serve read moved
    # And the odd serve really does read differently, so the equality above says something.
    rule = "behind_server_trophy_toss_arm_vertical"
    frames = u.to_frames(odd, "behind_server")
    readings = u.read_rules_2d(frames, u.serve_events(odd), [m for m in u.body_rules("behind_server") if m.id == rule])
    assert not pros.in_band(readings[rule]["value"], plain["views"]["behind_server"]["rules"][rule])


def test_a_left_hander_is_mirrored_to_read_right_handed(tmp_path):
    k = _bend_seen_from_behind()
    left = next(iter(u.LEFT_HANDED))
    serves = _pro_serves("Righty", 30) | _pro_serves(left, 30, serve=u.mirror(k))

    _, written, out = _run(tmp_path, serves)

    right_view = json.loads((out / "righty.json").read_text())["views"]["behind_server"]
    lefty = json.loads((out / f"{left.lower().replace(' ', '_')}.json").read_text())
    assert (lefty["source_handedness"], lefty["mirrored"]) == ("left", True)
    for rid, entry in right_view["rules"].items():
        assert lefty["views"]["behind_server"]["rules"][rid]["median"] == pytest.approx(entry["median"], abs=1e-3)
    assert lefty["views"]["behind_server"]["movement"]["timing"] == right_view["movement"]["timing"]
    assert json.loads((out / "righty.json").read_text())["mirrored"] is False


def test_a_pro_with_a_court_level_profile_keeps_it(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    court = {"schema": 1, "pro_id": "pro_a", "name": "Pro A", "views": {"behind_server": {"rules": {}, "skeleton": {}}}}
    (out / "pro_a.json").write_text(json.dumps(court))

    text, written, _ = _run(tmp_path, _pro_serves("Pro A", 30), out_dir=out)

    assert written == [] and json.loads((out / "pro_a.json").read_text()) == court
    assert "has a court-level profile and keeps it" in text


def test_a_rerun_replaces_a_dataset_profile(tmp_path):
    first = _run(tmp_path / "a", _pro_serves("Pro A", 30))[2]
    again = _run(tmp_path / "b", _pro_serves("Pro A", 35), out_dir=first)[2]

    assert json.loads((again / "pro_a.json").read_text())["views"]["behind_server"]["serves_fitted"] == 28


def test_an_unplaced_release_leaves_the_release_stretch_out_rather_than_guessing_it(tmp_path):
    # The toss wrist is above the nose from the first frame, so no crossing is found and there is no release.
    k = _bend_seen_from_behind()
    k[:, J["left_wrist"], 2] = k[:, J["nose"], 2] + 0.2

    _, _, out = _run(tmp_path, _pro_serves("Pro A", 30, serve=k))
    view = json.loads((out / "pro_a.json").read_text())["views"]["behind_server"]

    assert "release_to_trophy_pose" not in view["movement"]["stretches"]
    assert not {r for r in view["rules"] if "release" in r}
    assert view["movement"]["timing"] == {}


# ---------------------------------------------------------------------------
# The engine, with the shipped profiles
# ---------------------------------------------------------------------------

def test_the_shipped_us_open_profiles_follow_the_plan():
    profiles = _dataset_profiles()
    assert len(profiles) > 1
    for profile in profiles.values():
        view = profile["views"]["behind_server"]
        assert list(profile["views"]) == ["behind_server"]
        assert view["serves_fitted"] + view["serves_held_out"] >= 30
        assert set(view["rules"]) <= set(up.AGREED_RULES)
        assert set(view["movement"]["stretches"]) == set(mv.RELEASE_STRETCHES)
        assert (profile["credit"]["authors"], profile["credit"]["license"]) == ("Wang et al., University of Virginia", "CC BY 4.0")
    assert not set(profiles) & {"carlos_alcaraz", "ben_shelton"}


@pytest.mark.asyncio
@pytest.mark.parametrize("pro_id", sorted(_dataset_profiles())[:3])
async def test_a_us_open_pro_compares_the_five_checkpoints_and_the_release_bounded_stretches(pro_id):
    body = (await _analyze(_body(ALCARAZ_HELD[0], pro_id=pro_id))).json()
    comparison = body["pro_comparison"]
    movement = comparison["movement"]
    first, second = movement["stretches"]

    assert comparison["pro_id"] == pro_id
    assert {c["rule_id"] for c in comparison["checkpoints"]} <= set(up.AGREED_RULES)
    # The trophy elbow row is active in the engine but not in the profile; the contact hip row is switched off.
    assert len(comparison["checkpoints"]) == len(up.AGREED_RULES)
    assert [s["stretch"] for s in movement["stretches"]] == list(mv.RELEASE_STRETCHES)
    assert (first["start_event"], first["end_event"]) == ("release", "trophy_pose")
    assert first["start_time"] == pytest.approx(movement["events"]["release"])
    # The release to trophy pose time and the trophy-pose readings ride on the stretch that ends there.
    assert mv.TIMING_FEATURE in {f["feature"] for f in first["features"]}
    assert {f["feature"] for f in first["features"] if f["point"] == "trophy_pose"} == {"hitting elbow height", "body lean over the front foot"}
    assert mv.TIMING_FEATURE not in {f["feature"] for f in second["features"]}
    assert len(first["skeleton"]) == 13 and all(len(p) == 21 for p in first["skeleton"].values())


@pytest.mark.asyncio
async def test_a_us_open_pro_in_a_shadow_swing_keeps_the_movement_and_drops_the_release_checkpoints():
    pro_id = sorted(_dataset_profiles())[0]
    body = (await _analyze(_body(ALCARAZ_HELD[0], pro_id=pro_id, swing="shadow"))).json()["pro_comparison"]

    assert [s["stretch"] for s in body["movement"]["stretches"]] == list(mv.RELEASE_STRETCHES)
    assert not [c for c in body["checkpoints"] if c["phase"] == "release"]


@pytest.mark.asyncio
async def test_a_us_open_pro_has_no_open_side_profile():
    response = await _analyze(_body(ALCARAZ_HELD[0], pro_id=sorted(_dataset_profiles())[0], view="open_side"))

    assert response.status_code == 400


def test_a_profile_with_release_to_trophy_pose_puts_the_timing_there_and_not_on_a_start_stretch():
    profile = pros.PROFILES[sorted(_dataset_profiles())[0]]["views"]["behind_server"]["movement"]
    court = pros.PROFILES["carlos_alcaraz"]["views"]["behind_server"]["movement"]

    assert mv.timing_stretch(profile) == "release_to_trophy_pose"
    assert mv.timing_stretch(court) == "start_to_trophy_pose"
    assert mv.timing_stretch({"stretches": {"trophy_pose_to_contact": {}}}) is None
