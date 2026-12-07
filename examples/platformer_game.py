"""An original playable platformer used by the automated movement test."""

import argparse


STEP_MS = 20
GAP = (90, 130)
TUNNEL = (170, 195)
EXIT = 200
JUMP = 1
INTERACT = 2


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


def keyboard_state(keys):
    """Map keyboard keys to the same state shape used by the simulated pad."""
    horizontal = int("right" in keys) - int("left" in keys)
    vertical = -int("down" in keys)
    buttons = tuple(code for key, code in (("space", JUMP), ("e", INTERACT)) if key in keys)
    return buttons, (horizontal, vertical)


class PlatformerWindow:
    def __init__(self, root, *, ignore_jump=False):
        from tkinter import Canvas, Label

        self.root = root
        self.ignore_jump = ignore_jump
        self.game = Platformer(ignore_jump=ignore_jump)
        self.keys = set()
        root.title("JakeLabs GameTest Core | Platformer")
        root.configure(bg="#172326")
        root.resizable(False, False)
        Label(root, text="JakeLabs GameTest Core", bg="#172326", fg="#48d8c5",
              font=("Segoe UI", 19, "bold"), anchor="w").pack(fill="x", padx=20, pady=(14, 8))
        self.canvas = Canvas(root, width=960, height=464, bg=PALETTE["field"], highlightthickness=0)
        self.canvas.pack(padx=20)
        self.status = Label(root, bg="#172326", fg="#e4eeef", anchor="w", font=("Segoe UI", 11))
        self.status.pack(fill="x", padx=20, pady=(10, 4))
        Label(root, text="Arrow keys: move and crouch   Space: jump   E: interact   R: restart",
              bg="#172326", fg="#b4c5c8", anchor="w", font=("Segoe UI", 10)).pack(fill="x", padx=20, pady=(0, 14))
        root.bind("<KeyPress>", self.press)
        root.bind("<KeyRelease>", self.release)
        root.bind("<FocusOut>", lambda _event: self.keys.clear())
        root.bind("<Escape>", lambda _event: root.destroy())
        self.tick()

    def press(self, event):
        key = event.keysym.lower()
        if key == "r":
            self.game = Platformer(ignore_jump=self.ignore_jump)
        else:
            self.keys.add(key)

    def release(self, event):
        self.keys.discard(event.keysym.lower())

    def tick(self):
        self.game.step(keyboard_state(self.keys))
        self.draw()
        self.root.after(STEP_MS, self.tick)

    def draw(self):
        game = self.game
        self.canvas.delete("all")
        shapes = level_shapes(x=game.x, height=game.height, crouching=game.crouching,
                              fell=game.fell, finished=game.finished)
        for left, top, right, bottom, shade in shapes:
            self.canvas.create_rectangle(left * 4, top * 4, right * 4, bottom * 4,
                                         fill=PALETTE[shade], outline="")
        for x, y, text in ((110, 103, "Gap"), (181, 67, "Low tunnel"), (204, 69, "Exit")):
            self.canvas.create_text(x * 4, y * 4, text=text, fill="#b4c5c8", font=("Segoe UI", 11))
        status = "Course completed. Press R to play again." if game.finished else (
            "The player fell into the pit. Press R to retry." if game.fell else
            "Reach the exit. Jump over the gap and crouch under the tunnel."
        )
        if game.ignore_jump:
            status = "Broken-jump build  |  " + status
        self.status.configure(text=status)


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
