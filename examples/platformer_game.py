"""An original playable platformer used by the automated movement test."""

import argparse

if __package__:
    from .platformer_input import INTERACT, JUMP, NEUTRAL, ControllerReader, combine_inputs, controller_labels, keyboard_state
else:
    from platformer_input import INTERACT, JUMP, NEUTRAL, ControllerReader, combine_inputs, controller_labels, keyboard_state


STEP_MS = 20
GAP = (90, 130)
TUNNEL = (170, 195)
EXIT = 200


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


PALETTE = {
    "field": "#1d2d30",
    "pit": "#142023",
    "ground": "#11685e",
    "trim": "#48d8c5",
    "obstacle": "#355053",
    "player": "#e4eeef",
    "failure": "#ffb38a",
}


def level_shapes(*, x, height, crouching, fell, finished):
    """World-space rectangles shared by the game window and the evidence clip."""
    near_bank, far_bank = GAP
    tunnel_start, tunnel_end = TUNNEL
    feet = 91 - height
    player_height = 4 if crouching else 8
    return (
        (0, 0, 240, 116, "field"),
        (near_bank, 91, far_bank, 116, "pit"),
        (0, 91, near_bank, 116, "ground"),
        (far_bank, 91, 240, 116, "ground"),
        (0, 91, near_bank, 92, "trim"),
        (far_bank, 91, 240, 92, "trim"),
        (tunnel_start, 74, tunnel_end, 85, "obstacle"),
        (EXIT - 3, 76, EXIT + 9, 91, "trim" if finished else "obstacle"),
        (EXIT - 1, 78, EXIT + 7, 91, "field"),
        (x - 3, feet - player_height, x + 3, feet, "failure" if fell else "player"),
    )


class PlatformerWindow:
    def __init__(self, root, *, ignore_jump=False, controller=None):
        from tkinter import Canvas, Label

        self.root = root
        self.ignore_jump = ignore_jump
        self.game = Platformer(ignore_jump=ignore_jump)
        self.keys = set()
        self.focused = True
        self.restart_held = False
        self.controller = controller if controller is not None else ControllerReader()
        root.title("JakeLabs GameTest Core | Platformer")
        root.configure(bg="#172326")
        root.resizable(False, False)
        Label(root, text="JakeLabs GameTest Core", bg="#172326", fg="#48d8c5",
              font=("Segoe UI", 19, "bold"), anchor="w").pack(fill="x", padx=20, pady=(12, 7))
        self.canvas = Canvas(root, width=960, height=348, bg=PALETTE["field"], highlightthickness=0)
        self.canvas.pack(padx=20)
        self.status = Label(root, bg="#172326", fg="#e4eeef", anchor="w", font=("Segoe UI", 11))
        self.status.pack(fill="x", padx=20, pady=(6, 4))
        self.overlay = Canvas(root, width=960, height=204, bg="#172326", highlightthickness=0)
        self.overlay.pack(padx=20, pady=(0, 10))
        root.bind("<KeyPress>", lambda event: self.keys.add(event.keysym.lower()))
        root.bind("<KeyRelease>", lambda event: self.keys.discard(event.keysym.lower()))
        root.bind("<FocusIn>", lambda _event: self.set_focus(True))
        root.bind("<FocusOut>", lambda _event: self.set_focus(False))
        root.bind("<Escape>", lambda _event: self.close())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()

    def set_focus(self, focused):
        self.focused = focused
        if not focused:
            self.keys.clear()

    def close(self):
        self.controller.close()
        self.root.destroy()

    def tick(self):
        pad = self.controller.poll()
        restart = "r" in self.keys or (pad is not None and "start" in pad.buttons)
        if self.focused:
            if restart and not self.restart_held:
                self.game = Platformer(ignore_jump=self.ignore_jump)
            else:
                self.game.step(combine_inputs(keyboard_state(self.keys), pad.movement() if pad else NEUTRAL))
        self.restart_held = restart
        self.draw(pad)
        self.root.after(STEP_MS, self.tick)

    def draw(self, pad=None):
        game = self.game
        self.canvas.delete("all")
        shapes = level_shapes(x=game.x, height=game.height, crouching=game.crouching,
                              fell=game.fell, finished=game.finished)
        for left, top, right, bottom, shade in shapes:
            self.canvas.create_rectangle(left * 4, top * 3, right * 4, bottom * 3,
                                         fill=PALETTE[shade], outline="")
        for x, y, text in ((110, 103, "Gap"), (181, 67, "Low tunnel"), (204, 69, "Exit")):
            self.canvas.create_text(x * 4, y * 3, text=text, fill="#b4c5c8", font=("Segoe UI", 11))
        status = "Course completed. Press R or menu to play again." if game.finished else (
            "The player fell into the pit. Press R or menu to retry." if game.fell else
            "Reach the exit. Jump over the gap and crouch under the tunnel."
        )
        if game.ignore_jump:
            status = "Broken-jump build  |  " + status
        self.status.configure(text=status)
        self.draw_inputs(pad)

    def draw_inputs(self, pad):
        canvas = self.overlay
        canvas.delete("all")
        accent = PALETTE["trim"]
        muted = "#b4c5c8"
        backdrop = "#26383b"
        key_fill = "#172326"

        def text(x, y, label, shade=muted, size=10):
            canvas.create_text(x, y, text=label, fill=shade, anchor="w", font=("Segoe UI", size))

        def tile(x, y, width, label, active):
            canvas.create_rectangle(x, y, x + width, y + 29, fill=accent if active else key_fill, outline="")
            canvas.create_text(x + width / 2, y + 14, text=label, fill=key_fill if active else muted,
                               font=("Segoe UI Symbol", 10, "bold"))

        canvas.create_rectangle(0, 0, 321, 203, fill=backdrop, outline="")
        canvas.create_rectangle(337, 0, 959, 203, fill=backdrop, outline="")
        text(15, 19, "Keyboard", PALETTE["player"], 13)
        text(16, 49, "Move and crouch")
        for x, label, key in ((16, "←", "left"), (59, "→", "right"), (102, "↓", "down"),
                              (160, "A", "a"), (203, "D", "d"), (246, "S", "s")):
            tile(x, 66, 38, label, key in self.keys)
        for x, width, label, key in ((16, 92, "Space", "space"), (119, 62, "E", "e"), (192, 92, "R", "r")):
            tile(x, 114, width, label, key in self.keys)
        for x, label in ((16, "Jump"), (119, "Interact"), (192, "Restart")):
            text(x, 168, label)

        family = pad.family if pad else "Gamepad"
        buttons = pad.buttons if pad else frozenset()
        labels = controller_labels(family, pad.name if pad else "")
        text(352, 19, family + " controller", PALETTE["player"], 13)
        name = pad.name if pad else self.controller.status
        canvas.create_text(353, 43, text=name, anchor="w", width=340, fill=muted, font=("Segoe UI", 10))
        if pad is not None:
            text(699, 19, f"{labels[0]}  Jump  |  {labels[1]}  Interact", accent)
            text(699, 43, f"{labels[9]}  Restart")
        else:
            text(699, 19, "Keyboard is ready")
        shell = "#3b5759"
        canvas.create_oval(535, 68, 807, 175, fill=shell, outline="")
        canvas.create_oval(539, 98, 617, 187, fill=shell, outline="")
        canvas.create_oval(728, 98, 804, 187, fill=shell, outline="")

        def stick(x, y, axes, pressed):
            canvas.create_oval(x - 22, y - 22, x + 22, y + 22, fill=key_fill, outline="")
            dx, dy = axes[0] * 12, -axes[1] * 12
            canvas.create_oval(x + dx - 8, y + dy - 8, x + dx + 8, y + dy + 8,
                               fill=accent if pressed or any(axes) else muted, outline="")

        left_center = (596, 131) if family == "PlayStation" else (576, 104)
        dpad_center = (571, 103) if family == "PlayStation" else (607, 142)
        stick(*left_center, pad.left_stick if pad else (0, 0), "ls" in buttons)
        stick(697, 143, pad.right_stick if pad else (0, 0), "rs" in buttons)
        dx, dy = dpad_center
        for key, offset_x, offset_y in (("up", 0, -11), ("down", 0, 11),
                                        ("dleft", -11, 0), ("dright", 11, 0)):
            x, y = dx + offset_x, dy + offset_y
            canvas.create_rectangle(x - 5, y - 5, x + 5, y + 5,
                                    fill=accent if key in buttons else key_fill, outline="")
        for key, label, x, y in (
            ("south", labels[0], 750, 132), ("east", labels[1], 776, 107),
            ("west", labels[2], 724, 107), ("north", labels[3], 750, 82),
        ):
            canvas.create_oval(x - 12, y - 12, x + 12, y + 12,
                               fill=accent if key in buttons else key_fill, outline="")
            canvas.create_text(x, y, text=label if family != "Gamepad" else label[0],
                               fill=key_fill if key in buttons else muted, font=("Segoe UI Symbol", 11, "bold"))
        lt, rt = pad.triggers if pad else (0, 0)
        for x, y, label, active in (
            (357, 74, labels[4], "left" in buttons), (357, 112, labels[6], lt > 0.1),
            (357, 150, labels[8], "back" in buttons), (832, 74, labels[5], "right" in buttons),
            (832, 112, labels[7], rt > 0.1), (832, 150, labels[9], "start" in buttons),
        ):
            tile(x, y, 108, label, active)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-jump", action="store_true", help="Launch the intentionally broken game build")
    args = parser.parse_args()
    from tkinter import Tk

    root = Tk()
    PlatformerWindow(root, ignore_jump=args.no_jump)
    root.mainloop()


if __name__ == "__main__":
    main()
