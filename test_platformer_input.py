"""Check the playable example's keyboard and controller input mappings."""

import unittest

from examples.platformer_input import (
    ControllerState,
    combine_inputs,
    controller_family,
    controller_labels,
    keyboard_state,
    normalized_axis,
)


class PlatformerInputTests(unittest.TestCase):
    def test_keyboard_and_controller_can_play_together(self):
        keyboard = keyboard_state({"a", "s", "space"})
        controller = ControllerState("Xbox Wireless Controller", "Xbox", frozenset({"east"}),
                                     (1, 0), (0, 0), (0, 0))
        self.assertEqual(combine_inputs(keyboard, controller.movement()), ((1, 2), (-1, -1)))

    def test_playstation_profile_and_dpad(self):
        family = controller_family("Wireless Controller", "050000004c050000e60c000000000000")
        pad = ControllerState("DualSense Wireless Controller", family, frozenset({"south", "dright", "down"}),
                              (0, 0), (0, 0), (0, 0))
        self.assertEqual(family, "PlayStation")
        self.assertEqual(controller_labels(family, pad.name)[:2], ("×", "○"))
        self.assertEqual(controller_labels(family, pad.name)[8:10], ("Create", "Options"))
        self.assertEqual(pad.movement(), ((1,), (1, -1)))

    def test_xbox_variant_and_unknown_device_labels(self):
        self.assertEqual(controller_family("Xbox 360 Controller"), "Xbox")
        self.assertEqual(controller_labels("Xbox", "Xbox 360 Controller")[8:10], ("Back", "Start"))
        self.assertEqual(controller_family("Wireless Controller"), "Gamepad")
        self.assertEqual(normalized_axis(2000), 0.0)
        self.assertEqual(normalized_axis(-32768), -1.0)
