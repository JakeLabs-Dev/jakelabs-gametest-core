"""Run timed controller inputs through an original platformer level."""

import argparse
import json
from pathlib import Path

from jakelabs_gametest.reporting import build_report, print_report
from jakelabs_gametest.scenario import FakePad, Scenario, compare_states, execute


STEP_MS = 20
GAP = (90, 130)
TUNNEL = (170, 195)
EXIT = 200
JUMP = 1
INTERACT = 2
SPEC_PATH = Path(__file__).with_name("platformer_scenario.json")


class Platformer:
    """A fixed-step game with gravity, a gap, a low tunnel, and an exit."""

    def __init__(self, *, ignore_jump=False):
        self.ignore_jump = ignore_jump
        self.x = 30
        self.height = 0
        self.vertical_speed = 0
        self.previous_buttons = ()
        self.crouching = False
        self.moved_left = False
        self.moved_right = False
        self.jumped_from_left_bank = False
        self.crossed_gap = False
        self.cleared_tunnel = False
        self.fell = False
        self.finished = False

    def step(self, state):
        if self.fell or self.finished:
            return
        buttons, (horizontal, vertical) = state
        self.crouching = vertical <= -0.5
        jump_pressed = JUMP in buttons and JUMP not in self.previous_buttons
        self.previous_buttons = buttons

        old_x, old_height = self.x, self.height
        grounded = self.height == 0 and self.has_floor(self.x)
        if grounded:
            self.vertical_speed = 13 if jump_pressed and not self.ignore_jump else 0
            if self.vertical_speed:
                self.jumped_from_left_bank = self.x < GAP[0]

        movement = 5 if horizontal >= 0.5 else -5 if horizontal <= -0.5 else 0
        proposed_x = max(0, min(220, self.x + movement))
        if self.crouching or not TUNNEL[0] <= proposed_x < TUNNEL[1]:
            self.x = proposed_x
        self.moved_left |= self.x < old_x
        self.moved_right |= self.x > old_x

        self.height += self.vertical_speed
        if self.height <= 0 <= old_height and self.has_floor(self.x):
            self.height = 0
            self.vertical_speed = 0
            self.crossed_gap |= (
                self.jumped_from_left_bank and old_height > 0 and self.x >= GAP[1]
            )
        else:
            self.vertical_speed -= 2
        self.fell = self.height <= -20
        self.cleared_tunnel |= self.crouching and TUNNEL[0] <= old_x < TUNNEL[1] <= self.x
        self.finished = self.x >= EXIT and self.height == 0 and INTERACT in buttons

    @staticmethod
    def has_floor(position):
        return position < GAP[0] or position >= GAP[1]

    def checks(self):
        observations = {
            "Walk left and right": (self.moved_left and self.moved_right, "The player moved in both directions."),
            "Jump and land": (self.crossed_gap, "The player landed beyond the gap."),
            "Crouch under the tunnel": (self.cleared_tunnel, "The player exited the low tunnel while crouched."),
            "Open the exit": (self.finished, "The game observed the player open the exit."),
            "Avoid falling": (not self.fell, "The player stayed out of the pit."),
        }
        reason = "The player fell into the pit." if self.fell else "The level did not observe this outcome."
        return {
            name: ("PASS", description) if observed else ("FAIL", reason)
            for name, (observed, description) in observations.items()
        }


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-jump", action="store_true", help="Simulate a regression that ignores jump input")
    parser.add_argument("--json", action="store_true", help="Emit the report as JSON")
    parser.add_argument("--trace", type=Path, help="Save controller and game states to a new JSON file")
    args = parser.parse_args()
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

    game = Platformer(ignore_jump=args.no_jump)
    report = run_level(game, observe=record_frame if args.trace is not None else None)
    if args.trace is not None:
        try:
            with args.trace.open("x", encoding="utf-8") as stream:
                report["evidence"]["trace"] = args.trace.name
                json.dump({"frames": frames, "report": report}, stream, indent=2)
                stream.write("\n")
        except OSError as exc:
            report["evidence"].pop("trace", None)
            report["checks"].append({"name": "Save trace", "status": "UNVERIFIED", "detail": str(exc)})
            if report["status"] == "PASS":
                report["status"] = "UNVERIFIED"
    return print_report(report, as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
