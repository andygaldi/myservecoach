#!/usr/bin/env python3
"""
export_app_pros.py — the pro list and skeleton points the iOS app ships (P7i part 4).

The app's Mimic picker lists the pros that have a profile for the chosen camera angle, and the
results screen draws a pro's median skeleton over each phase frame. Both read one bundled file,
MyServeCoach/MyServeCoach/App/Resources/ProProfiles.json, written here from backend/pros/*.json so
the app and the engine cannot name different pros. Only the id, name and skeleton points leave the
backend: Assessment bands and targets come back in each analysis response. Set Goal lists each
goal's pro target before any serve is recorded (P7i part 5), so the included checkpoints' metric,
median and match band are bundled too, and so are the stretches a movement goal can name (part 6c). A profile rebuilt with new numbers or a redrawn skeleton
needs an app release, so tests/test_export_app_pros.py fails when the committed file is out of date.

Usage:
    python backend/tools/export_app_pros.py          # rewrite the file
    python backend/tools/export_app_pros.py --check  # exit 1 when the file is out of date
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.engine.movement import STRETCHES  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
PROS_DIR = REPO / "backend" / "pros"
APP_FILE = REPO / "MyServeCoach" / "MyServeCoach" / "App" / "Resources" / "ProProfiles.json"


def credit_line(credit: dict) -> str:
    """The attribution a profile built on a dataset carries, as the app shows it."""
    return f"{credit['source']}, {credit['authors']}, {credit['license']}"


def build(pros_dir: Path = PROS_DIR) -> dict:
    """Pros with court-level footage first (Alcaraz, Shelton), then the dataset's pros, each group
    by name, so the picker leads with the pros whose whole serve is measured."""
    profiles = [json.loads(path.read_text()) for path in pros_dir.glob("*.json")]
    pros = []
    for profile in sorted(profiles, key=lambda p: ("credit" in p, p["name"])):
        pros.append({
            "id": profile["pro_id"],
            "name": profile["name"],
            **({"credit": credit_line(profile["credit"])} if "credit" in profile else {}),
            "views": {
                view: {
                    "skeleton": {phase: sk["joints"] for phase, sk in data["skeleton"].items()},
                    # The stretches a Set Goal "move like" target can be set on, in the order of the
                    # serve, so the list shows them before any serve is recorded (P7i part 6c).
                    "movement_stretches": [
                        stretch for stretch in STRETCHES if stretch in data.get("movement", {}).get("stretches", {})
                    ],
                    "goals": {
                        rule_id: {"metric": e["metric"], "target": e["median"], "match_band": e["match_band"]}
                        for rule_id, e in sorted(data["rules"].items())
                        if e.get("included")
                    },
                }
                for view, data in sorted(profile["views"].items())
            },
        })
    return {"schema": 1, "pros": pros}


def render(document: dict) -> str:
    return json.dumps(document, indent=1, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is out of date")
    args = parser.parse_args()
    text = render(build())
    if args.check:
        current = APP_FILE.read_text() if APP_FILE.exists() else ""
        if current != text:
            print(f"{APP_FILE.relative_to(REPO)} is out of date: run backend/tools/export_app_pros.py")
            return 1
        return 0
    APP_FILE.write_text(text)
    print(f"wrote {APP_FILE.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
