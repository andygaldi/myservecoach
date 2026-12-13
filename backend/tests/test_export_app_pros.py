"""P7i parts 4 and 5: the pro list, skeleton points and goal targets the iOS app bundles.

Intent: the task's words ("a Mimic picker listing Standard plus the pros with a profile for that
angle", "the pro's dashed skeleton"). The app reads ProProfiles.json for both, so it must name
exactly the pros and views the engine has profiles for, with the engine's own skeleton points.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import export_app_pros  # noqa: E402


def _write_profile(directory: Path, pro_id: str, name: str, views: dict) -> None:
    (directory / f"{pro_id}.json").write_text(json.dumps({"schema": 1, "pro_id": pro_id, "name": name, "views": views}))


RULES = {
    "x": {"included": True, "metric": "angle", "median": 90.0, "match_band": [80.0, 100.0], "n": 7},
    "y": {"included": False, "metric": "angle", "median": 10.0, "match_band": [0.0, 20.0], "n": 7},
}
X_GOAL = {"x": {"metric": "angle", "target": 90.0, "match_band": [80.0, 100.0]}}


def _view(joints: dict) -> dict:
    return {"rules": RULES, "skeleton": {"trophy_pose": {"n": 7, "joints": joints}}}


def test_each_pro_lists_the_views_it_has_a_profile_for_with_only_its_skeleton_points(tmp_path):
    _write_profile(tmp_path, "pro_a", "Pro A", {"behind_server": _view({"nose": [0.1, 1.4]})})
    _write_profile(tmp_path, "pro_b", "Pro B", {"behind_server": _view({"nose": [0.2, 1.5]}), "open_side": _view({"nose": [0.3, 1.6]})})

    document = export_app_pros.build(tmp_path)

    assert document == {
        "schema": 1,
        "pros": [
            {"id": "pro_a", "name": "Pro A", "views": {"behind_server": {"skeleton": {"trophy_pose": {"nose": [0.1, 1.4]}}, "goals": X_GOAL, "movement_stretches": []}}},
            {
                "id": "pro_b",
                "name": "Pro B",
                "views": {
                    "behind_server": {"skeleton": {"trophy_pose": {"nose": [0.2, 1.5]}}, "goals": X_GOAL, "movement_stretches": []},
                    "open_side": {"skeleton": {"trophy_pose": {"nose": [0.3, 1.6]}}, "goals": X_GOAL, "movement_stretches": []},
                },
            },
        ],
    }


def test_the_committed_app_file_matches_the_shipped_profiles():
    assert export_app_pros.APP_FILE.read_text() == export_app_pros.render(export_app_pros.build())


def test_a_dataset_pro_carries_its_credit_and_court_level_pros_lead_the_list(tmp_path):
    credit = {"source": "2024 US Open 3D serve dataset", "authors": "Wang et al., University of Virginia", "license": "CC BY 4.0"}
    _write_profile(tmp_path, "a_dataset_pro", "A Dataset Pro", {"behind_server": _view({"nose": [0.1, 1.4]})})
    _write_profile(tmp_path, "z_court_pro", "Z Court Pro", {"behind_server": _view({"nose": [0.2, 1.5]})})
    path = tmp_path / "a_dataset_pro.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "credit": credit}))

    pros = export_app_pros.build(tmp_path)["pros"]

    assert [p["id"] for p in pros] == ["z_court_pro", "a_dataset_pro"]
    assert "credit" not in pros[0]
    assert pros[1]["credit"] == "2024 US Open 3D serve dataset, Wang et al., University of Virginia, CC BY 4.0"


def test_a_pro_lists_the_movement_stretches_its_profile_holds_in_the_order_of_the_serve(tmp_path):
    # Intent: P7i part 6c lists "Move like <pro>" targets before any serve is recorded, so the app
    # reads which stretches the profile holds. A profile cut at the toss release holds no start.
    view = {**_view({"nose": [0.1, 1.4]}), "movement": {"stretches": {"trophy_pose_to_contact": {}, "release_to_trophy_pose": {}}}}
    _write_profile(tmp_path, "pro_a", "Pro A", {"behind_server": view})

    exported = export_app_pros.build(tmp_path)["pros"][0]["views"]["behind_server"]

    assert exported["movement_stretches"] == ["release_to_trophy_pose", "trophy_pose_to_contact"]
