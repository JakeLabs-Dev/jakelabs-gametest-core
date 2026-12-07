"""Run the controller scenario against an original two-step beacon game."""

import argparse
import csv
import json
from pathlib import Path

from .beacon_evidence import BeaconCapture, RenderedBeaconSource, replay
from .reporting import build_report, print_report
from .scenario import FakePad, NEUTRAL, Scenario, execute


class BeaconGame:
    """Move to the beacon, activate it, then move down to the exit."""

    def __init__(self):
        self.position = (0, 0)
        self.visited = [self.position]
        self.beacon_lit = False
        self.finished = False
        self.previous = NEUTRAL

    def observe(self, state):
        buttons, (x, y) = state
        previous_buttons, (previous_x, previous_y) = self.previous
        self.previous = state
        if self.finished:
            return
        if x >= .25 > previous_x:
            self.position = (1, self.position[1])
        if y <= -.25 < previous_y:
            self.position = (self.position[0], 1)
        if self.position != self.visited[-1]:
            self.visited.append(self.position)
        if self.position == (1, 0) and 1 in buttons and 1 not in previous_buttons:
            self.beacon_lit = True
        self.finished = self.beacon_lit and self.position == (1, 1)

    def checks(self):
        route = [(0, 0), (1, 0), (1, 1)]
        return {
            'Game movement': (('PASS', 'The game observed both moves in order.')
                              if self.visited == route else ('FAIL', f'Observed route {self.visited}.')),
            'Beacon and exit': (('PASS', 'The game activated the beacon and reached the exit.')
                                if self.finished else ('FAIL', 'The beacon or exit objective was missed.')),
            'Observed neutral': (('PASS', 'The game observed all controls released.')
                                 if self.previous == NEUTRAL else ('FAIL', 'The game observed a held input.')),
        }


def run_fake(scenario, game, capture=None):
    pad = FakePad()

    def sample(elapsed):
        game.observe(pad.state)
        if capture is not None:
            capture.sample(elapsed, game)

    events, checks = execute(scenario, pad, wait_until=sample)
    sample(events[-1][0] * 1000)
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario', type=Path)
    evidence_args = parser.add_mutually_exclusive_group()
    evidence_args.add_argument('--capture', type=Path, help='Save rendered frames to a new directory')
    evidence_args.add_argument('--capture-avi', type=Path, metavar='PARENT',
                               help='Write rendered Beacon frames via the live recorder')
    evidence_args.add_argument('--replay', type=Path, help='Verify an existing Beacon capture')
    parser.add_argument('--windows', action='store_true', help='Use a dedicated Windows virtual pad')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if args.windows and (args.replay is not None or args.capture_avi is not None):
        parser.error('--windows can be used with --capture, but not --replay or --capture-avi')
    case = {'id': args.scenario.stem, 'revision': 0}
    checks = {}
    evidence = {}
    try:
        scenario = Scenario.parse(json.loads(args.scenario.read_text(encoding='utf-8-sig')))
        case = {'id': scenario.case_id, 'revision': scenario.revision}
        if args.replay is not None:
            checks, evidence = replay(args.replay)
        else:
            game = BeaconGame()
            if args.capture_avi is not None:
                capture = RenderedBeaconSource()
            else:
                capture = BeaconCapture(args.capture) if args.capture is not None else None
            if capture is not None:
                capture.sample(0, game)
            if args.windows:
                from .windows_controller import run_windows_demo
                checks, observation_available = run_windows_demo(scenario, game, capture=capture)
            else:
                checks = run_fake(scenario, game, capture=capture)
                observation_available = True
            if observation_available:
                checks.update(game.checks())
                if args.capture_avi is not None:
                    folder = capture.record(args.capture_avi)
                    recorded, evidence = replay(folder)
                    evidence['recording'] = folder.name
                    checks.update(recorded)
                elif capture is not None:
                    capture.finish()
                    recorded, evidence = replay(capture.folder)
                    checks.update(recorded)
    except (OSError, ValueError, KeyError, TypeError, ImportError, RuntimeError, csv.Error) as exc:
        checks['Demo evidence'] = ('UNVERIFIED', str(exc))
    return print_report(build_report(case, checks, evidence), as_json=args.json)


if __name__ == '__main__':
    raise SystemExit(main())
