"""Use GameTest Core to check a game outcome and capture its input timeline."""

import argparse
import json
from pathlib import Path

from jakelabs_gametest.reporting import build_report, print_report
from jakelabs_gametest.scenario import (
    FakePad,
    Scenario,
    compare_states,
    execute,
    write_timeline,
)


ACTION = 1
SPEC_PATH = Path(__file__).with_name("door_scenario.json")


class DoorGame:
    """An original toy game with one action button and a door sensor."""

    def __init__(self, *, blocked):
        self.blocked = blocked
        self.door_open = False

    def on_input(self, state):
        buttons, _ = state
        if ACTION in buttons and not self.blocked:
            self.door_open = True

    def observe_door(self):
        return self.door_open


class DoorPad(FakePad):
    """Feed each committed controller state into the test game."""

    def __init__(self, game):
        super().__init__()
        self.game = game

    def update(self):
        super().update()
        self.game.on_input(self.state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blocked", action="store_true", help="Simulate a door that fails to open")
    parser.add_argument("--write-timeline", type=Path, help="Save controller events to a new CSV")
    args = parser.parse_args()
    scenario = Scenario.parse(json.loads(SPEC_PATH.read_text(encoding="utf-8")))
    game = DoorGame(blocked=args.blocked)
    events, checks = execute(scenario, DoorPad(game))
    records = ((seconds, json.loads(detail)) for seconds, _, detail in events)
    checks["Controller timeline"] = compare_states(scenario, records)
    checks["Door opens"] = (
        ("PASS", "The game reports an open door.")
        if game.observe_door()
        else ("FAIL", "The game still reports a closed door.")
    )

    evidence = {}
    if args.write_timeline is not None:
        try:
            write_timeline(args.write_timeline, events)
            evidence["timeline"] = str(args.write_timeline)
        except OSError as exc:
            checks["Save timeline"] = ("UNVERIFIED", str(exc))

    case = {"id": scenario.case_id, "revision": scenario.revision}
    return print_report(build_report(case, checks, evidence), as_json=False)


if __name__ == "__main__":
    raise SystemExit(main())
