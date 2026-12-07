import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from jakelabs_gametest.demo import BeaconGame, run_fake
from jakelabs_gametest.frames import frame_reference
from jakelabs_gametest.scenario import FakePad, NEUTRAL, Scenario, compare_states, execute


DEMO = Path(__file__).parent / 'qa' / 'scenarios' / 'core_controller_demo.json'


def demo():
    return json.loads(DEMO.read_text(encoding='utf-8'))


class GameTestCoreTests(unittest.TestCase):
    def test_fake_run_and_timeline_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            timeline = Path(folder) / 'timeline.csv'
            run = self.run_cli(DEMO, '--write-timeline', timeline)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout)['status'], 'PASS')
            with timeline.open(encoding='utf-8') as stream:
                self.assertEqual(stream.readline().strip(), 'elapsed_seconds,event,detail')
            replay = self.run_cli(DEMO, '--timeline', timeline)
            self.assertEqual(replay.returncode, 0, replay.stderr)
            self.assertEqual(json.loads(replay.stdout)['status'], 'PASS')

    def test_deadline_releases_active_input_and_skips_later_pulses(self):
        spec = demo()
        spec['deadline_ms'] = 75
        backend = FakePad()
        events, checks = execute(Scenario.parse(spec), backend)
        self.assertEqual(checks['Command deadline'][0], 'FAIL')
        self.assertEqual(checks['Neutral release'][0], 'PASS')
        self.assertEqual(backend.state, NEUTRAL)
        self.assertEqual([stamp for stamp, _, _ in events], [0.0, .05, .075])

    def test_failed_update_attempts_neutral_without_logging_failed_input(self):
        backend = FakePad()
        real_update = backend.update

        def fail_active_update():
            if backend.buttons:
                raise RuntimeError('pad failure')
            real_update()

        with patch.object(backend, 'update', side_effect=fail_active_update) as update:
            events, checks = execute(Scenario.parse(demo()), backend)
        self.assertEqual(update.call_count, 3)
        self.assertEqual(checks['Input execution'], ('FAIL', 'pad failure'))
        self.assertEqual(checks['Neutral release'][0], 'PASS')
        self.assertEqual(backend.state, NEUTRAL)
        self.assertEqual(len(events), 1)

    def test_cli_distinguishes_failed_assertions_from_missing_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            case = Path(folder) / 'scenario.json'
            spec = demo()
            spec['expected_states'][1]['buttons'] = [2]
            case.write_text(json.dumps(spec), encoding='utf-8')
            failure = self.run_cli(case)
            self.assertEqual(failure.returncode, 1, failure.stderr)
            self.assertEqual(json.loads(failure.stdout)['status'], 'FAIL')
            missing = self.run_cli(case, '--timeline', Path(folder) / 'absent.csv')
            self.assertEqual(missing.returncode, 2, missing.stderr)
            self.assertEqual(json.loads(missing.stdout)['status'], 'UNVERIFIED')

    def test_other_controller_states_do_not_verify_the_requested_actor(self):
        spec = demo()
        events, _ = execute(Scenario.parse(spec), FakePad())
        records = [(stamp, json.loads(detail)) for stamp, _, detail in events]
        different_actor = copy.deepcopy(spec)
        different_actor['actor'] = 'Other pad'
        result, _ = compare_states(Scenario.parse(different_actor), records)
        self.assertEqual(result, 'UNVERIFIED')

    def test_original_demo_observes_movement_activation_and_release(self):
        game = BeaconGame()
        run = run_fake(Scenario.parse(demo()), game)
        self.assertEqual(run['Neutral release'][0], 'PASS')
        self.assertEqual(game.position, (1, 1))
        self.assertTrue(game.beacon_lit)
        self.assertEqual({status for status, _ in game.checks().values()}, {'PASS'})

    def test_game_objective_can_fail_even_when_inputs_match(self):
        spec = demo()
        spec['pulses'][0]['buttons'] = []
        spec['expected_states'][1]['buttons'] = []
        scenario = Scenario.parse(spec)
        game = BeaconGame()
        checks = run_fake(scenario, game)
        events, _ = execute(scenario, FakePad())
        records = [(stamp, json.loads(detail)) for stamp, _, detail in events]
        self.assertEqual(compare_states(scenario, records)[0], 'PASS')
        self.assertEqual(checks['Neutral release'][0], 'PASS')
        self.assertEqual(game.checks()['Beacon and exit'][0], 'FAIL')

    def test_late_live_scheduler_does_not_start_expired_pulse(self):
        backend = FakePad()
        scenario = Scenario.parse(demo())
        now = 0

        def wait_until(target):
            nonlocal now
            now = target + 120

        events, checks = execute(scenario, backend, wait_until=wait_until, clock_ms=lambda: now)
        self.assertEqual(checks['Command deadline'][0], 'FAIL')
        self.assertEqual(checks['Neutral release'][0], 'PASS')
        self.assertEqual(backend.state, NEUTRAL)
        self.assertEqual(len(events), 1)

    def test_frame_capture_replays_without_running_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Path(folder) / 'beacon'
            result = self.run_demo(DEMO, '--capture', capture)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['evidence']['final_frame'], 'frame-0002.ppm#0')
            replayed = self.run_demo(DEMO, '--replay', capture)
            self.assertEqual(replayed.returncode, 0, replayed.stderr)
            names = {check['name'] for check in json.loads(replayed.stdout)['checks']}
            self.assertEqual(names, {'Recorded movement', 'Recorded beacon and exit'})

            (capture / 'frame-0001.ppm').write_bytes(b'incomplete')
            unreadable = self.run_demo(DEMO, '--replay', capture)
            self.assertEqual(unreadable.returncode, 2, unreadable.stderr)
            self.assertIn('invalid Beacon image', unreadable.stdout)

    def test_recorded_frames_report_an_unlit_beacon_as_a_failed_objective(self):
        with tempfile.TemporaryDirectory() as folder:
            capture = Path(folder) / 'beacon'
            scenario = Path(folder) / 'no-action.json'
            spec = demo()
            spec['pulses'][0]['buttons'] = []
            scenario.write_text(json.dumps(spec), encoding='utf-8')
            result = self.run_demo(scenario, '--capture', capture)
            self.assertEqual(result.returncode, 1, result.stderr)
            replayed = self.run_demo(scenario, '--replay', capture)
            self.assertEqual(replayed.returncode, 1, replayed.stderr)
            self.assertIn('Recorded beacon and exit', replayed.stdout)

    def test_frame_reference_rejects_a_path_outside_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            for reference in ('../escape.ppm#0', r'..\escape.ppm#0', 'frame.ppm#-1'):
                with self.subTest(reference=reference), self.assertRaises(ValueError):
                    frame_reference(Path(folder), reference)

    @staticmethod
    def run_demo(*args):
        return subprocess.run([sys.executable, '-B', '-S', '-m', 'jakelabs_gametest.demo',
                               *map(str, args), '--json'],
                              cwd=DEMO.parents[2], capture_output=True, text=True, check=False)

    @staticmethod
    def run_cli(*args):
        return subprocess.run([sys.executable, '-B', '-m', 'jakelabs_gametest.scenario',
                               *map(str, args), '--json'],
                              cwd=DEMO.parents[2], capture_output=True, text=True, check=False)


if __name__ == '__main__':
    unittest.main()
