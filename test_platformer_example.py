"""Check that game regressions fail even when all inputs match."""

import unittest

from examples.platformer_test import Platformer, run_level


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
