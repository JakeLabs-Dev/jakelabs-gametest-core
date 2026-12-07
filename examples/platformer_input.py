"""Keyboard and optional SDL controller input for the playable platformer."""

from dataclasses import dataclass
import os


JUMP = 1
INTERACT = 2
NEUTRAL = ((), (0, 0))
BUTTON_NAMES = {
    "Xbox": ("A", "B", "X", "Y", "LB", "RB", "LT", "RT", "View", "Menu", "LS", "RS"),
    "PlayStation": ("×", "○", "□", "△", "L1", "R1", "L2", "R2", "Share", "Options", "L3", "R3"),
    "Gamepad": ("South", "East", "West", "North", "L", "R", "LT", "RT", "Back", "Start", "LS", "RS"),
}
SDL_BUTTONS = (
    ("south", "A"), ("east", "B"), ("west", "X"), ("north", "Y"),
    ("left", "LEFTSHOULDER"), ("right", "RIGHTSHOULDER"),
    ("back", "BACK"), ("start", "START"), ("ls", "LEFTSTICK"), ("rs", "RIGHTSTICK"),
    ("up", "DPAD_UP"), ("down", "DPAD_DOWN"),
    ("dleft", "DPAD_LEFT"), ("dright", "DPAD_RIGHT"),
)


def controller_family(name, guid=""):
    name = name.casefold()
    if any(label in name for label in ("playstation", "dualshock", "dualsense", "ps3", "ps4", "ps5")):
        return "PlayStation"
    if "xbox" in name or "xinput" in name:
        return "Xbox"
    # USB and Bluetooth GUIDs can expose a little-endian USB vendor ID.
    if len(guid) == 32 and guid[:4].lower() in {"0300", "0500"}:
        return {"4c05": "PlayStation", "5e04": "Xbox"}.get(guid[8:12].lower(), "Gamepad")
    return "Gamepad"


def controller_labels(family, name):
    labels = BUTTON_NAMES[family]
    name = name.casefold()
    if family == "PlayStation" and ("dualsense" in name or "ps5" in name):
        return labels[:8] + ("Create",) + labels[9:]
    if family == "Xbox" and "360" in name:
        return labels[:8] + ("Back", "Start") + labels[10:]
    return labels


def keyboard_state(keys):
    horizontal = int(bool({"right", "d"} & keys)) - int(bool({"left", "a"} & keys))
    vertical = -int(bool({"down", "s"} & keys))
    buttons = tuple(code for key, code in (("space", JUMP), ("e", INTERACT)) if key in keys)
    return buttons, (horizontal, vertical)


def combine_inputs(keyboard, controller):
    kb_buttons, (kb_x, kb_y) = keyboard
    pad_buttons, (pad_x, pad_y) = controller
    return tuple(sorted(set(kb_buttons) | set(pad_buttons))), (kb_x or pad_x, kb_y or pad_y)


def normalized_axis(value):
    if abs(value) < 8000:
        return 0.0
    return round(value / (32768 if value < 0 else 32767), 2)


@dataclass(frozen=True)
class ControllerState:
    name: str
    family: str
    buttons: frozenset
    left_stick: tuple
    right_stick: tuple
    triggers: tuple

    def movement(self):
        buttons = tuple(code for key, code in (("south", JUMP), ("east", INTERACT)) if key in self.buttons)
        horizontal = int("dright" in self.buttons) - int("dleft" in self.buttons)
        vertical = int("up" in self.buttons) - int("down" in self.buttons)
        return buttons, (horizontal or self.left_stick[0], vertical or self.left_stick[1])

    def is_active(self):
        return bool(self.buttons or any(self.left_stick + self.right_stick) or max(self.triggers) > 0.1)


class ControllerReader:
    """Poll SDL game controllers independently of the Tk window event loop."""

    def __init__(self):
        self.status = "Controller setup required"
        self.devices = {}
        self.previous = {}
        self.selected = None
        self.pg = None
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
        try:
            import pygame
            from pygame._sdl2 import controller
        except ImportError:
            return
        try:
            pygame.display.init()
            pygame.joystick.init()
            controller.init()
        except pygame.error:
            pygame.quit()
            self.status = "Controller input unavailable"
            return
        self.pg, self.sdl = pygame, controller
        self.scan()

    def scan(self):
        pg, sdl = self.pg, self.sdl
        self.devices = {key: value for key, value in self.devices.items() if value[0].attached()}
        for index in range(sdl.get_count()):
            if not sdl.is_controller(index):
                continue
            try:
                joystick = pg.joystick.Joystick(index)
                key = joystick.get_instance_id()
                if key not in self.devices:
                    name = sdl.name_forindex(index) or joystick.get_name() or "Controller"
                    self.devices[key] = (sdl.Controller(index), name, controller_family(name, joystick.get_guid()))
            except pg.error:
                continue
        self.status = "No controller connected" if self.devices or not sdl.get_count() else "Controller has no SDL mapping"

    def read(self, gamepad, name, family):
        pg = self.pg
        buttons = frozenset(label for label, suffix in SDL_BUTTONS
                            if gamepad.get_button(getattr(pg, "CONTROLLER_BUTTON_" + suffix)))
        left = (normalized_axis(gamepad.get_axis(pg.CONTROLLER_AXIS_LEFTX)),
                -normalized_axis(gamepad.get_axis(pg.CONTROLLER_AXIS_LEFTY)))
        right = (normalized_axis(gamepad.get_axis(pg.CONTROLLER_AXIS_RIGHTX)),
                 -normalized_axis(gamepad.get_axis(pg.CONTROLLER_AXIS_RIGHTY)))
        triggers = tuple(round(max(0, gamepad.get_axis(axis)) / 32767, 2)
                         for axis in (pg.CONTROLLER_AXIS_TRIGGERLEFT, pg.CONTROLLER_AXIS_TRIGGERRIGHT))
        return ControllerState(name, family, buttons, left, right, triggers)

    def poll(self):
        if self.pg is None:
            return None
        pg = self.pg
        changes = (pg.JOYDEVICEADDED, pg.JOYDEVICEREMOVED, pg.CONTROLLERDEVICEADDED, pg.CONTROLLERDEVICEREMOVED)
        if any(event.type in changes for event in pg.event.get()):
            self.scan()
        states = {}
        for key, (gamepad, name, family) in self.devices.items():
            if gamepad.attached():
                try:
                    states[key] = self.read(gamepad, name, family)
                except pg.error:
                    continue
        for key, state in states.items():
            if state.is_active() and state != self.previous.get(key):
                self.selected = key
        if self.selected not in states:
            self.selected = next(iter(states), None)
        self.previous = states
        return states.get(self.selected)

    def close(self):
        if self.pg is not None:
            self.pg.quit()
