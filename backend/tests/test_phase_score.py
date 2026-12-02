"""P7d: tools/phase_score.py reports labeled phases that detect_phases places outside tolerance.

Uses the committed behind-server keypoint and detection fixtures and the hand labels in
tools/behind_server_phase_labels.json.
"""

import json
from pathlib import Path

from app.engine.context import ServeContext
from tools.left_right_check import load_fixture
from tools.phase_score import _tolerances, load_detections, score_clip

STEM = "behind_right_flat_1serve_30fps_720x1280_galdi"
FIXTURES = Path(__file__).parent / "fixtures"
LABELS = json.loads((Path(__file__).parent.parent / "tools" / "behind_server_phase_labels.json").read_text())


def _score(serves):
    return score_clip(
        load_fixture(FIXTURES / "behind_server" / f"{STEM}.json.gz"),
        load_detections(FIXTURES / "behind_server_detections" / f"{STEM}.json.gz"),
        serves,
        {**_tolerances(LABELS), "release": 0.15},
        ServeContext(view="behind_server"),
    )


def test_labeled_phases_inside_tolerance_report_no_misses():
    count, misses = _score(LABELS["videos"][STEM])

    assert (count, misses) == (1, [])


def test_a_label_a_second_away_is_reported_with_its_signed_offset():
    serve = LABELS["videos"][STEM][0]
    shifted = [{**serve, "phases": {**serve["phases"], "contact": serve["phases"]["contact"] + 1.0}}]

    _, misses = _score(shifted)

    assert len(misses) == 1
    assert misses[0].startswith("serve 1 contact: -1.0")


def test_a_serve_count_mismatch_is_reported_instead_of_phases():
    serve = LABELS["videos"][STEM][0]

    count, misses = _score([serve, {**serve, "serve_index": 2}])

    assert count == 1
    assert misses == ["expected 2 serve(s), detected 1"]
