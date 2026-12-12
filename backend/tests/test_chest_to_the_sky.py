"""P7n part 3: the chest-to-the-sky Set Goal goal, open side.

Intent: the approved plan (MYSE-120) and the captain's pick of 15 degrees as the target. The goal
reads the most backward neck-over-pelvis lean from 0.2 s before trophy pose to contact, is
optional (never a fault in Assessment) and passes when the lean back reaches the target.

Expected values are the lab readings from that plan, typed here: the dense, hand-labeled reading of
each real open-side pro serve (Alcaraz 6.5-29.1 degrees back, Shelton 22.2-30.8; 7 of 9 reach 15)
and the player's range (9.8 back to 0.5 forward, median 5.8 back). The fixtures are the app's
sample grid doubled (1/30 s) with hand-labeled phases, so a reading may differ from the dense one
by the lab's 1.5 degrees.
"""

import functools
import json
from pathlib import Path

import pytest

from app.engine.context import ServeContext
from app.engine.phases import segment_serves
from app.engine.goal_cues import directional_spoken_cue
from app.engine.rules import RULES_BY_ID, active_rules, compute_rule_value, evaluate_rules
from app.engine.scoring import UnknownGoalRuleId, score_segment, validate_goal_rule_id
from app.models import ServePhase
from tools.left_right_check import load_fixture

ROOT = Path(__file__).parent
LABELS = ROOT.parent / "tools" / "pro_phase_labels.json"
GOAL = "chest_to_the_sky"
CUE = "Throw your chest up to the sky as you drive up, if your back allows."
LAB_ERROR_DEGREES = 1.5

# Dense labeled lean back in degrees, by serve id.
PRO_LEAN_BACK = {
    "alcaraz_side_iw26_00952": 16.4,
    "alcaraz_side_iw26_01027": 8.3,
    "alcaraz_side_iw26_01099": 6.5,
    "alcaraz_side_ao26_01314": 26.4,
    "alcaraz_side_ao26_01428": 29.1,
    "shelton_side_iw26_02183": 25.7,
    "shelton_side_iw26_02318": 30.8,
    "shelton_side_iw26_02395": 29.2,
    "shelton_side_iw26s_00290": 22.2,
}
PLAYER_RANGE_BACK = (-0.5, 9.8)


@functools.cache
def _serve(serve_id: str) -> dict:
    return next(s for s in json.loads(LABELS.read_text())["serves"] if s["id"] == serve_id)


@functools.cache
def _frames(serve_id: str):
    return load_fixture(ROOT / "fixtures" / "pro_serves" / f"{serve_id}.json.gz")


def _labeled_phase_frames(serve_id: str) -> dict:
    frames = _frames(serve_id)
    return {
        ServePhase(p): min(frames, key=lambda f: abs(f.timestamp - _serve(serve_id)["phases"][p]))
        for p in ("trophy_pose", "contact")
    }


def _goal_result(serve_id: str):
    frames = _frames(serve_id)
    return score_segment(frames, goal_rule_id=GOAL, context=ServeContext(view="open_side")).goal_result


@pytest.mark.parametrize("serve_id,lab", PRO_LEAN_BACK.items())
def test_a_pro_serve_reads_within_the_lab_error_of_its_dense_labeled_lean(serve_id, lab):
    value = compute_rule_value(RULES_BY_ID[GOAL], _labeled_phase_frames(serve_id), None, _frames(serve_id))
    assert value == pytest.approx(lab, abs=LAB_ERROR_DEGREES)


def test_seven_of_nine_pro_serves_reach_the_fifteen_degree_target():
    target = RULES_BY_ID[GOAL].threshold
    assert target == 15
    reached = [
        sid for sid in PRO_LEAN_BACK
        if compute_rule_value(RULES_BY_ID[GOAL], _labeled_phase_frames(sid), None, _frames(sid)) >= target
    ]
    assert len(reached) == 7
    assert set(PRO_LEAN_BACK) - set(reached) == {"alcaraz_side_iw26_01027", "alcaraz_side_iw26_01099"}


@pytest.mark.parametrize("serve_id,passes", [("shelton_side_iw26_02318", True), ("alcaraz_side_iw26_01099", False)])
def test_the_goal_passes_when_the_lean_back_reaches_the_target(serve_id, passes):
    result = _goal_result(serve_id)
    assert result.measured
    assert result.passed is passes
    assert (result.cue is None) is passes


def test_a_missed_goal_speaks_the_chest_cue_and_phase_is_contact():
    result = _goal_result("alcaraz_side_iw26_01099")
    assert result.spoken_cue == CUE
    assert result.phase == ServePhase.contact
    assert result.cue.measured_value < RULES_BY_ID[GOAL].threshold


def test_the_rule_message_and_spoken_cue_are_the_agreed_wording():
    rule = RULES_BY_ID[GOAL]
    assert rule.message == CUE
    assert directional_spoken_cue(rule, 5.0) == CUE


def test_the_players_open_side_swings_read_inside_the_labs_range_and_miss_the_target():
    # The player's own open-side clip: serve, practice swing, serve. All three read the same body.
    stem = "open_right_shadowswing_2serve_30fps_720x1280_galdi"
    context = ServeContext(view="open_side")
    frames = load_fixture(ROOT / "fixtures" / "shadow_swing" / f"{stem}.json.gz")
    segments = segment_serves(frames, context=context)
    assert len(segments) == 3
    low, high = PLAYER_RANGE_BACK
    for segment in segments:
        goal = score_segment(segment, goal_rule_id=GOAL, context=context).goal_result
        assert goal.measured and not goal.passed
        assert low <= goal.cue.measured_value <= high


def test_the_goal_is_optional_so_assessment_never_reports_it():
    # alcaraz_side_iw26_01099 leans back 6.5 degrees, short of the target.
    frames = _frames("alcaraz_side_iw26_01099")
    context = ServeContext(view="open_side")
    assert GOAL not in {c.rule_id for c in score_segment(frames, context=context).cues}
    assert GOAL not in {r.id for r in active_rules("open_side", "court")}
    assert GOAL not in {r.id for r in active_rules("open_side", "court", goal_rule_id="trophy_toss_arm_vertical")}
    assert GOAL in {r.id for r in active_rules("open_side", "court", goal_rule_id=GOAL)}
    assert GOAL in {c.rule_id for c in score_segment(frames, goal_rule_id=GOAL, context=context).cues}


def test_a_swing_with_no_frames_around_it_is_unmeasured_not_missed():
    rule = RULES_BY_ID[GOAL]
    phases = _labeled_phase_frames("shelton_side_iw26_02318")
    assert compute_rule_value(rule, phases, None, None) is None
    assert compute_rule_value(rule, {}, None, _frames("shelton_side_iw26_02318")) is None
    assert evaluate_rules(phases, view="open_side", goal_rule_id=GOAL) == []


def test_the_goal_is_valid_from_the_open_side_only():
    validate_goal_rule_id(GOAL, ServeContext(view="open_side"))
    validate_goal_rule_id(GOAL, ServeContext(view="open_side", swing="shadow"))
    with pytest.raises(UnknownGoalRuleId):
        validate_goal_rule_id(GOAL, ServeContext(view="behind_server"))
