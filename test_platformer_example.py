"""Check that game regressions fail even when all inputs match."""

import unittest

from examples.platformer_game import Platformer
from examples.platformer_report import first_failure
from examples.platformer_test import capture_run, run_level


class PlatformerExampleTests(unittest.TestCase):
    def test_script_completes_the_level(self):
        game = Platformer()

        report = run_level(game)

        self.assertEqual(report["status"], "PASS")
        self.assertTrue(game.finished)

    def test_ignored_jump_keeps_input_evidence_but_fails_the_game(self):
        game = Platformer(ignore_jump=True)

        report = run_level(game)

        results = {check["name"]: check["status"] for check in report["checks"]}
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(results["Controller timeline"], "PASS")
        self.assertEqual(results["Jump and land"], "FAIL")
        self.assertTrue(game.fell)

    def test_trace_reports_buttons_even_when_the_game_ignores_them(self):
        frames = []

        def observe(elapsed_ms, game, state):
            frames.append((elapsed_ms, game.height, state))

        run_level(Platformer(ignore_jump=True), observe=observe)

        self.assertIn((420, 0, ((1,), (1, 0))), frames)
        self.assertIn((1000, -20, ((2,), (0, 0))), frames)
        self.assertEqual(frames[-1], (1020, -20, ((), (0.0, 0.0))))

    def test_bug_report_marks_first_fall_and_clip_time(self):
        capture = capture_run(Platformer(ignore_jump=True))

        failure = first_failure(capture["frames"])

        self.assertEqual(failure["check"], "Avoid falling")
        self.assertEqual(failure["elapsed_ms"], 540)
        self.assertEqual(failure["video_seconds"], 5.625)
        self.assertEqual(failure["buttons"], (1,))
