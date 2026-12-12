"""P7i part 3: the held-out serves graded through the engine (tools/pro_engine_grades.py).

Intent: the task's words, "report the held-out grading of each pro through the engine". The counts
are the report's own numbers for the 4 committed held-out behind-server serves, typed from a run,
without the hip drive row, which P7n part 1 switched off.
"""

import json
from collections import Counter

from tools.pro_engine_grades import engine_grades
from tools.pro_profile import DEFAULT_LABELS


def _own_tally(pro_id: str) -> Counter:
    labels = json.loads(DEFAULT_LABELS.read_text())
    owner = {s["id"]: s["pro"].lower().replace(" ", "_") for s in labels["serves"]}
    tally: Counter = Counter()
    for serve_id, per_pro in engine_grades(labels, "behind_server").items():
        if owner[serve_id] == pro_id:
            tally.update(c.grade for c in per_pro[pro_id].values())
    return tally


def test_alcaraz_held_out_serves_grade_match_or_close_through_the_engine():
    assert _own_tally("carlos_alcaraz") == Counter(match=9, close=3)


def test_shelton_held_out_serves_include_one_serve_whose_release_the_engine_places_late():
    # shelton_behind_dec25_04642: the engine puts release at the trophy-pose frame, 0.4 s after the
    # hand label, so its release and trophy readings grade off (the release-timing gap, MYSE-62).
    assert _own_tally("ben_shelton") == Counter(match=7, close=1, off=4)
