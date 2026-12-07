# JakeLabs GameTest Core

GameTest Core is an Apache 2.0 developer preview for running repeatable controller scenarios and verifying outcomes from captured gameplay. The original Beacon demo moves a player to a beacon, activates it, and reaches an exit. You can check the submitted controller states and the captured game frames separately.

## Try the Beacon demo

Install Python 3.12 or newer. Download the source ZIP, the Python wheel, and the Beacon demo ZIP from [the v0.1.0.dev4 assets](https://github.com/JakeLabs-Dev/jakelabs-gametest-core/releases/tag/v0.1.0.dev4). Use the release asset named `gametest-core-0.1.0.dev4-source.zip`. Extract the two ZIPs beside the wheel so you have sibling folders named `jakelabs-gametest-core` and `beacon-demo`. Open a terminal in `jakelabs-gametest-core`.

```text
python -m venv .venv
```

Activate the environment with `./.venv/Scripts/Activate.ps1` in PowerShell or `source .venv/bin/activate` in a POSIX shell. Then run:

```text
python -m pip install --no-index ../jakelabs_gametest_core-0.1.0.dev4-py3-none-any.whl
python -I -m jakelabs_gametest.demo qa/scenarios/core_controller_demo.json
python -I -m jakelabs_gametest.demo qa/scenarios/core_controller_demo.json --replay ../beacon-demo
python -I -m jakelabs_gametest.scenario qa/scenarios/core_controller_demo.json --timeline ../beacon-demo/input-timeline.csv
```

Expect each command after installation to report `PASS`. The demo checks both moves, beacon activation, exit arrival, and neutral controls. The frame replay verifies the route and objective from the saved pixels. The input replay checks the submitted controller timeline. These steps use an original demo, Python's standard library, and a simulated controller. They require no commercial game or driver.

## Share your results

We welcome reports from first-time testers, including successful runs. Tell us which check you reached, where setup was unclear, and what you would test in your own game. Include your OS, Python version, and any relevant terminal output. [Share your Beacon demo results](https://github.com/JakeLabs-Dev/jakelabs-gametest-core/issues/new?template=beacon_demo_feedback.md) or see [CONTRIBUTING.md](CONTRIBUTING.md).

## Test your own game

Follow the [door integration example](examples/README.md) to define a scenario, connect an input adapter, and check an outcome reported by the game. The [platformer example](examples/README.md#test-a-platformers-movement) adds walking, jumping, crouching, and an exit interaction.

## Capture your own evidence

```text
python -m jakelabs_gametest.demo qa/scenarios/core_controller_demo.json --capture beacon-evidence
python -m jakelabs_gametest.demo qa/scenarios/core_controller_demo.json --replay beacon-evidence --json
python -m jakelabs_gametest.scenario qa/scenarios/core_controller_demo.json --write-timeline demo-inputs.csv
python -m jakelabs_gametest.scenario qa/scenarios/core_controller_demo.json --timeline demo-inputs.csv
```

Use new paths for captures. The commands use exit code 0 for pass, 1 for failure, and 2 for unverified evidence. The input scenario uses a simulated clock by default.

## Optional adapters

- Install `.[video]` for AVI capture and replay. Pass `--capture-avi <parent-directory>` to record the rendered demo through the shared recording worker.
- On Windows, install `.[windows]` and pass `--windows` for a live test with a dedicated virtual controller. It requires an existing working ViGEmBus installation and an available XInput slot. Review [the upstream retirement notice](https://docs.nefarius.at/projects/ViGEm/End-of-Life/) before configuring a new machine. In PowerShell, set `$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = 'true'` before installing the extra to skip the bundled driver installer. Keep the demo window focused.

## Run the tests

```text
python -B -S -m unittest discover -v
```

The tests cover input timing, neutral release, frame replay, failed game objectives, and invalid references. See [LICENSE](LICENSE) and [NOTICE](NOTICE) for license and attribution.
