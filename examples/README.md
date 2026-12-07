# Test your own game

This example checks that a controller action opens a door in a small original game. It runs from the repository root with Python 3.12 or newer. It uses a simulated controller and requires no window, driver, or extra Python packages.

```text
python -B -m examples.door_test
python -B -m examples.door_test --blocked
```

The first run exits with code 0. The second exits with code 1 because the game reports a closed door, even though the controller timeline still passes.

## Use the same pattern in your game

1. Edit [door_scenario.json](door_scenario.json) to describe one action with a measurable outcome. The example presses button 1 at 50 ms, releases it at 150 ms, and verifies those controller states against a 250 ms deadline. Use the button code your adapter expects.
2. Replace the [DoorPad input adapter](door_test.py) with your test harness. The example's `update()` forwards each committed input state to its in-process game. For a real-time harness supply `execute()` with a monotonic elapsed-time callback in milliseconds and a wait function that waits until the given elapsed time.
3. Replace `observe_door()` with an observation from the game. Read a test hook exposed by your game, or check a captured frame for a visible result. If the game updates asynchronously, wait for the state change with a bounded timeout. Use that observation to decide whether the action succeeded.

## Save and verify the input timeline

```text
python -B -m examples.door_test --write-timeline door-run.csv
python -B -m jakelabs_gametest.scenario examples/door_scenario.json --timeline door-run.csv
```

Choose a new filename for each capture. The replay checks timestamps and controller states. The door assertion runs separately during the example.

## Test a platformer's movement

Run the original [platformer scenario](platformer_scenario.json) from the repository root with Python 3.12 or newer. It uses a simulated pad and a fixed physics step, so runs are repeatable without a driver or game engine.

```text
python -B -m examples.platformer_test
python -B -m examples.platformer_test --no-jump
```

The test walks left and right, jumps and lands across a gap, crouches through a low tunnel, and opens the exit. With `--no-jump`, the game ignores the jump button and the player falls. The gameplay checks fail while all 11 controller transitions still pass. Add `--json` to either command to get a machine-readable report. The normal run exits with code 0 and the broken run exits with code 1.

[The example code](platformer_test.py) advances the game in 20 ms steps between controller changes. For your own game, keep the controller schedule and the gameplay checks independent. Read the jump landing, crouch clearance, and exit state from your game or its recorded frames.

To export the controller overlay data, add `--trace platformer-trace.json`. The trace contains the committed button codes, left-stick axes, and game state at each simulation step, followed by the final neutral release. Button 1 is Jump and button 2 is Interact in this example. Use a new filename for each run.

## Play the desktop build and export a report

From the repository root:

```text
python -m examples.platformer_game
python -m examples.platformer_game --no-jump
```

The desktop window uses Python Tk. Use the arrow keys to walk and crouch, Space to jump, E to open the exit, and R to restart. The playable game and driver-free test share the same level and physics. The automated test supplies controller states directly to the game model.

To create an evidence bundle, install the optional `.[video]` extra and use an FFmpeg build with the `libopenh264` encoder. Run:

```text
python -m examples.platformer_report platformer-bug.zip
```

Use `--ffmpeg /path/to/ffmpeg` if the tool is outside PATH. The exporter reruns the broken-jump test and creates a new ZIP. Extract it and open `report.html` to see expected and observed behavior, the first fall in test time, and the link to that moment in the clip. The ZIP also contains the controller trace, test scenario, and playable game source.

### Play with a keyboard or controller

The playable window shows held keyboard keys and live controller inputs side by side. Keyboard controls work without optional packages. To enable Xbox, PlayStation, or another SDL-mapped controller when running from source, install `.[gamepad]` into the Python environment that launches the game:

```text
python -m pip install ".[gamepad]"
python -m examples.platformer_game
```

| Action | Keyboard | Xbox | PlayStation |
| --- | --- | --- | --- |
| Move | Left / Right or A / D | Left stick or D-pad | Left stick or D-pad |
| Crouch | Down or S | Stick or D-pad down | Stick or D-pad down |
| Jump | Space | A | Cross |
| Interact | E | B | Circle |
| Restart | R | Menu / Start | Options |

The overlay uses the active device name and the controller family that SDL reports. It switches when another controller is used. Devices that expose an Xbox emulation profile appear as Xbox. The live inputs control the game only when its window has focus. In the Windows download, run `SETUP-CONTROLLER.cmd` once before opening `PLAY.cmd` to enable controllers.
