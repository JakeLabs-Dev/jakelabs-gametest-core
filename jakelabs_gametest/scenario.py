"""Run a versioned controller scenario against a fake pad or recorded evidence."""

import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path

from .inputs import RecordedPad, neutralize
from .reporting import build_report, print_report
from .telemetry import TIMELINE_EVENT, encode_event, read_events


SCENARIO_VERSION = 1
MAX_DEADLINE_MS = 180_000
NEUTRAL = ((), (0.0, 0.0))


class FakePad:
    """Keep staged input separate from the last committed state, like a virtual pad."""

    def __init__(self):
        self.state = NEUTRAL
        self.reset()

    def reset(self):
        self.buttons = set()
        self.stick = (0.0, 0.0)

    def press_button(self, *, button):
        self.buttons.add(button)

    def left_joystick_float(self, *, x_value_float, y_value_float):
        self.stick = (x_value_float, y_value_float)

    def update(self):
        self.state = (tuple(sorted(self.buttons)), self.stick)


def milliseconds(value, field):
    if type(value) is not int or not 0 <= value <= MAX_DEADLINE_MS:
        raise ValueError(f'{field} must be an integer from 0 to {MAX_DEADLINE_MS} ms')
    return value


def input_state(buttons, stick):
    if not isinstance(buttons, list) or any(type(value) is not int or value <= 0 for value in buttons):
        raise ValueError('buttons must be a list of positive integer button codes')
    if (not isinstance(stick, list) or len(stick) != 2
            or any(type(value) not in (int, float) or not -1 <= value <= 1 for value in stick)):
        raise ValueError('left_stick must contain two values between -1 and 1')
    return tuple(sorted(set(buttons))), tuple(stick)


@dataclass(frozen=True)
class Scenario:
    case_id: str
    revision: int
    actor: str
    deadline: int
    pulses: tuple
    expected: tuple

    @classmethod
    def parse(cls, spec):
        if type(spec['schema_version']) is not int or spec['schema_version'] != SCENARIO_VERSION:
            raise ValueError('unsupported controller scenario schema version')
        if any(not isinstance(spec[key], str) or not spec[key].strip() for key in ('id', 'actor')):
            raise ValueError('scenario id and actor must be nonempty strings')
        if type(spec['revision']) is not int or spec['revision'] < 1:
            raise ValueError('scenario revision must be a positive integer')
        deadline = milliseconds(spec['deadline_ms'], 'deadline_ms')
        if not deadline or not isinstance(spec['pulses'], list) or not spec['pulses']:
            raise ValueError('scenario must have a positive deadline and one or more pulses')
        pulses = []
        previous_end = 0
        for pulse in spec['pulses']:
            start = milliseconds(pulse['at_ms'], 'at_ms')
            hold = milliseconds(pulse['hold_ms'], 'hold_ms')
            if not hold or start < previous_end:
                raise ValueError('pulses must have positive hold times and a non-overlapping schedule')
            previous_end = start + hold
            pulses.append((start, previous_end, input_state(pulse['buttons'], pulse['left_stick'])))
        if not isinstance(spec['expected_states'], list) or not spec['expected_states']:
            raise ValueError('expected_states must contain at least one observation')
        expected = tuple((milliseconds(row['at_ms'], 'at_ms'),
                          input_state(row['buttons'], row['left_stick']))
                         for row in spec['expected_states'])
        return cls(spec['id'], spec['revision'], spec['actor'], deadline, tuple(pulses), expected)


def execute(scenario, backend, *, wait_until=None, clock_ms=None):
    """Execute on a simulated or supplied monotonic clock and always attempt release."""
    events = []
    checks = {}
    now = 0

    def emit(kind, **data):
        elapsed = now if clock_ms is None else clock_ms()
        events.append((elapsed / 1000, TIMELINE_EVENT, encode_event(kind, data)))

    def advance(target):
        nonlocal now
        if wait_until is not None:
            wait_until(target)
        now = target

    pad = RecordedPad(backend, scenario.actor, emit)
    try:
        neutralize(pad)
        for start, end, (buttons, stick) in scenario.pulses:
            if start >= scenario.deadline:
                advance(scenario.deadline)
                checks['Command deadline'] = ('FAIL', 'A pulse could not start before the deadline.')
                break
            advance(start)
            if clock_ms is not None and clock_ms() >= min(end, scenario.deadline):
                checks['Command deadline'] = ('FAIL', 'The scheduler missed the active pulse window.')
                break
            pad.reset()
            for button in buttons:
                pad.press_button(button=button)
            pad.left_joystick_float(x_value_float=stick[0], y_value_float=stick[1])
            pad.update()
            advance(min(end, scenario.deadline))
            if end > scenario.deadline:
                checks['Command deadline'] = ('FAIL', 'An active pulse reached the deadline.')
                break
            neutralize(pad)
        else:
            checks['Command deadline'] = ('PASS', 'All pulses ended by the deadline.')
    except Exception as exc:
        checks['Input execution'] = ('FAIL', str(exc))
    finally:
        try:
            neutralize(pad)
            checks['Neutral release'] = ('PASS', 'The backend accepted a neutral state.')
        except Exception as exc:
            checks['Neutral release'] = ('FAIL', str(exc))
    return events, checks


def compare_states(scenario, records):
    """Compare exact state transitions, including their elapsed millisecond offset."""
    states = []
    for seconds, event in records:
        if event['kind'] != 'controller_state' or event['data']['actor'] != scenario.actor:
            continue
        data = event['data']
        states.append((round(seconds * 1000), input_state(data['buttons'], data['left_stick'])))
    if not states:
        return 'UNVERIFIED', f'No controller states found for {scenario.actor}.'
    if tuple(states) == scenario.expected:
        return 'PASS', f'All {len(states)} recorded state transitions matched.'
    for i, (expected, actual) in enumerate(zip(scenario.expected, states), 1):
        if expected != actual:
            return 'FAIL', f'Transition {i} expected {expected} and observed {actual}.'
    return 'FAIL', f'Expected {len(scenario.expected)} transitions and observed {len(states)}.'


def write_timeline(path, events):
    with path.open('x', encoding='utf-8', newline='') as stream:
        rows = csv.writer(stream)
        rows.writerow(('elapsed_seconds', 'event', 'detail'))
        for elapsed, kind, detail in events:
            rows.writerow((f'{elapsed:.3f}', kind, detail))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario', type=Path)
    timeline = parser.add_mutually_exclusive_group()
    timeline.add_argument('--timeline', type=Path, help='Validate an existing session timeline')
    timeline.add_argument('--write-timeline', type=Path, help='Save a new fake-pad timeline')
    parser.add_argument('--json', action='store_true', help='Print a JSON report')
    args = parser.parse_args()
    case = {'id': args.scenario.stem, 'revision': 0}
    checks = {}
    evidence = {}
    try:
        scenario = Scenario.parse(json.loads(args.scenario.read_text(encoding='utf-8-sig')))
        case = {'id': scenario.case_id, 'revision': scenario.revision}
        if args.timeline is not None:
            evidence['timeline'] = args.timeline.name
            records = read_events(args.timeline)
        else:
            events, checks = execute(scenario, FakePad())
            if args.write_timeline is not None:
                write_timeline(args.write_timeline, events)
                evidence['timeline'] = args.write_timeline.name
            records = ((elapsed, json.loads(detail)) for elapsed, _, detail in events)
        checks['Recorded controller states'] = compare_states(scenario, records)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, csv.Error) as exc:
        checks['Scenario evidence'] = ('UNVERIFIED', str(exc))
    return print_report(build_report(case, checks, evidence), as_json=args.json)


if __name__ == '__main__':
    raise SystemExit(main())
