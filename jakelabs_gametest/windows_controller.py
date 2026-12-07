"""Optional Windows input delivery and XInput observation for the beacon demo."""

import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import sys
import time

from .inputs import neutralize
from .scenario import execute


DISCONNECTED = 1167
XINPUT_A = 0x1000


class XInputGamepad(ctypes.Structure):
    _fields_ = [('buttons', wintypes.WORD), ('left_trigger', wintypes.BYTE),
                ('right_trigger', wintypes.BYTE), ('left_x', ctypes.c_short),
                ('left_y', ctypes.c_short), ('right_x', ctypes.c_short),
                ('right_y', ctypes.c_short)]


class XInputState(ctypes.Structure):
    _fields_ = [('packet', wintypes.DWORD), ('gamepad', XInputGamepad)]


class WindowsPad:
    def __init__(self, pad):
        self.pad = pad

    def reset(self):
        self.pad.reset()

    def update(self):
        self.pad.update()

    def press_button(self, *, button):
        if button != 1:
            raise ValueError('The beacon demo supports only the logical action button.')
        self.pad.press_button(button=XINPUT_A)

    def left_joystick_float(self, *, x_value_float, y_value_float):
        self.pad.left_joystick_float(x_value_float=x_value_float, y_value_float=y_value_float)


def read_slot(get_state, slot):
    state = XInputState()
    result = get_state(slot, ctypes.byref(state))
    if result == DISCONNECTED:
        return None
    if result:
        raise OSError(f'XInput error {result} for slot {slot}.')
    pad = state.gamepad
    buttons = (1,) if pad.buttons & XINPUT_A else ()
    return buttons, (max(-1, pad.left_x / 32767), max(-1, pad.left_y / 32767))


@contextmanager
def dedicated_pad(get_state, factory, pump):
    def slots():
        return {i for i in range(4) if read_slot(get_state, i) is not None}

    original = slots()
    if len(original) == 4:
        raise RuntimeError('All four XInput slots are in use.')
    pad = WindowsPad(factory())
    try:
        limit = time.monotonic() + 2
        while time.monotonic() < limit:
            pump()
            added = slots() - original
            if len(added) > 1:
                raise RuntimeError('More than one controller joined during the test.')
            if added:
                yield pad, added.pop()
                return
            time.sleep(.02)
        raise RuntimeError('Windows did not expose the new virtual controller through XInput.')
    finally:
        neutralize(pad)


def run_windows_demo(scenario, game, *, capture=None):
    if sys.platform != 'win32':
        raise RuntimeError('The optional Windows demo requires Windows with ViGEmBus installed.')
    import tkinter as tk
    import vgamepad

    get_state = ctypes.WinDLL('xinput1_4.dll', winmode=0x800).XInputGetState
    get_state.argtypes = (wintypes.DWORD, ctypes.POINTER(XInputState))
    get_state.restype = wintypes.DWORD
    user32 = ctypes.WinDLL('user32.dll', winmode=0x800)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
    user32.GetAncestor.restype = wintypes.HWND

    window = tk.Tk()
    try:
        window.title('JakeLabs Beacon GameTest Demo')
        window.resizable(False, False)
        canvas = tk.Canvas(window, width=300, height=250, bg='#151b24', highlightthickness=0)
        canvas.pack()
        canvas.create_text(150, 25, text='Beacon', fill='#f5f5f5', font=('', 18))
        beacon = canvas.create_rectangle(170, 65, 230, 125, fill='#835d20', outline='')
        canvas.create_rectangle(170, 145, 230, 205, fill='#246759', outline='')
        player = canvas.create_oval(80, 85, 100, 105, fill='#e5f3ff', outline='')
        window.update()
        window.lift()
        window.focus_force()
        window.update()
        handle = user32.GetAncestor(window.winfo_id(), 2)
        if not handle:
            raise RuntimeError('Could not identify the demo window.')

        def pump():
            window.update()
            if user32.GetForegroundWindow() != handle:
                raise RuntimeError('The demo lost focus. Controller inputs were released.')

        with dedicated_pad(get_state, vgamepad.VX360Gamepad, pump) as (pad, slot):
            def sample():
                pump()
                state = read_slot(get_state, slot)
                if state is None:
                    raise RuntimeError('The test controller disconnected.')
                game.observe(state)
                if capture is not None:
                    capture.sample(clock_ms(), game)
                x, y = game.position
                canvas.coords(player, 80 + 110 * x, 85 + 80 * y, 100 + 110 * x, 105 + 80 * y)
                if game.beacon_lit:
                    canvas.itemconfigure(beacon, fill='#d99839')

            started = time.monotonic()

            def clock_ms():
                return (time.monotonic() - started) * 1000

            def wait_until(target):
                while True:
                    sample()
                    remaining = target - clock_ms()
                    if remaining <= 0:
                        return
                    time.sleep(min(.005, remaining / 1000))

            _, checks = execute(scenario, pad, wait_until=wait_until, clock_ms=clock_ms)
            if any(checks.get(name, ('PASS',))[0] == 'FAIL'
                   for name in ('Input execution', 'Neutral release')):
                return checks, False
            wait_until(clock_ms() + 25)
            checks['Windows input source'] = ('PASS', f'The game read its own XInput slot {slot}.')
            return checks, True
    except tk.TclError as exc:
        raise RuntimeError(f'The demo window closed before verification. {exc}') from exc
    finally:
        try:
            window.destroy()
        except tk.TclError:
            pass
