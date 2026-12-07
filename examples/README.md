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
