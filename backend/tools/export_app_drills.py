#!/usr/bin/env python3
"""
export_app_drills.py — the drill under each cue, as the iOS app bundles it (P7n part 2).

Assessment results, history and the Set Goal goal list show a drill line under a cue's rule. The
goal list and old saved results have no analysis response to read it from, so the app reads one
bundled file, MyServeCoach/MyServeCoach/App/Resources/Drills.json, written here from
backend/drills.json so the app and /v1/analyze cannot word a drill differently.

Usage:
    python backend/tools/export_app_drills.py          # rewrite the file
    python backend/tools/export_app_drills.py --check  # exit 1 when the file is out of date
"""

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DRILLS_FILE = REPO / "backend" / "drills.json"
APP_FILE = REPO / "MyServeCoach" / "MyServeCoach" / "App" / "Resources" / "Drills.json"


def build(drills_file: Path = DRILLS_FILE) -> dict:
    document = json.loads(drills_file.read_text())
    return {
        "schema": 1,
        "drills": {
            rule_id: {"id": drill_id, "text": document["drills"][drill_id]}
            for rule_id, drill_id in sorted(document["rules"].items())
        },
    }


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
            print(f"{APP_FILE.relative_to(REPO)} is out of date: run backend/tools/export_app_drills.py")
            return 1
        return 0
    APP_FILE.write_text(text)
    print(f"wrote {APP_FILE.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
