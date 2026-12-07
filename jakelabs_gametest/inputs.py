"""Shared controller state observation and neutral release."""


def neutralize(pad):
    pad.reset()
    pad.update()


class RecordedPad:
    """Observe the requested button/stick state after a successful backend update."""

    def __init__(self, pad, actor, emit):
        self.pad = pad
        self.actor = actor
        self.emit = emit
        self.buttons = set()
        self.left_stick = (0.0, 0.0)
        self.last_sent = None

    def reset(self):
        self.pad.reset()
        self.buttons.clear()
        self.left_stick = (0.0, 0.0)

    def press_button(self, *, button):
        self.pad.press_button(button=button)
        self.buttons.add(int(button))

    def left_joystick_float(self, *, x_value_float, y_value_float):
        self.pad.left_joystick_float(x_value_float=x_value_float, y_value_float=y_value_float)
        self.left_stick = (float(x_value_float), float(y_value_float))

    def update(self):
        self.pad.update()
        buttons = tuple(sorted(self.buttons))
        state = (buttons, self.left_stick)
        if state != self.last_sent:
            self.last_sent = state
            self.emit('controller_state', actor=self.actor, buttons=buttons, left_stick=self.left_stick)
