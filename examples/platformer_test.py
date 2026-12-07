"""Run timed controller inputs through an original platformer level."""

import argparse
import json
from pathlib import Path

from examples.platformer_game import STEP_MS, Platformer
from jakelabs_gametest.reporting import build_report, print_report
from jakelabs_gametest.scenario import FakePad, Scenario, compare_states, execute


SPEC_PATH = Path(__file__).with_name("platformer_scenario.json")


def run_level(game, *, observe=None):
    scenario = Scenario.parse(json.loads(SPEC_PATH.read_text(encoding="utf-8")))
    pad = FakePad()
    tick = 0

    def advance(target_ms):
        nonlocal tick
        while tick + STEP_MS <= target_ms:
            game.step(pad.state)
            tick += STEP_MS
            if observe is not None:
                observe(tick, game, pad.state)

    if observe is not None:
        observe(tick, game, pad.state)
    events, checks = execute(scenario, pad, wait_until=advance)
    if observe is not None:
        observe(tick, game, pad.state)
    recorded = ((seconds, json.loads(detail)) for seconds, _, detail in events)
    checks["Controller timeline"] = compare_states(scenario, recorded)
    checks.update(game.checks())
    case = {"id": scenario.case_id, "revision": scenario.revision}
    return build_report(case, checks, {})


def capture_run(game):
    frames = []

    def record_frame(elapsed_ms, game, state):
        buttons, stick = state
        frames.append({
            "elapsed_ms": elapsed_ms,
            "x": game.x,
            "height": game.height,
            "crouching": game.crouching,
            "fell": game.fell,
            "finished": game.finished,
            "buttons": buttons,
            "left_stick": stick,
        })

    return {"frames": frames, "report": run_level(game, observe=record_frame)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-jump", action="store_true", help="Simulate a regression that ignores jump input")
    parser.add_argument("--json", action="store_true", help="Emit the report as JSON")
    parser.add_argument("--trace", type=Path, help="Save controller and game states to a new JSON file")
    args = parser.parse_args()
    game = Platformer(ignore_jump=args.no_jump)
    capture = capture_run(game) if args.trace is not None else None
    report = capture["report"] if capture is not None else run_level(game)
    if args.trace is not None:
        try:
            with args.trace.open("x", encoding="utf-8") as stream:
                report["evidence"]["trace"] = args.trace.name
                json.dump(capture, stream, indent=2)
                stream.write("\n")
        except OSError as exc:
            report["evidence"].pop("trace", None)
            report["checks"].append({"name": "Save trace", "status": "UNVERIFIED", "detail": str(exc)})
            if report["status"] == "PASS":
                report["status"] = "UNVERIFIED"
    return print_report(report, as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
