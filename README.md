# JakeLabs GameTest Core

Private preview for owner review. The preview uses original Beacon demo assets and synthetic controller inputs. GameTest Core is licensed under [Apache 2.0](LICENSE). See [NOTICE](NOTICE) for copyright attribution. The repository is still a local preview.

GameTest Core runs repeatable controller scenarios, records input evidence, and checks gameplay outcomes from observations. The included Beacon demo moves to a beacon, lights it, and reaches an exit. Controller telemetry and visual evidence can be checked separately.

## Run the demo

From the preview source directory, use Python 3.12 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\jakelabs-beacon.exe qa\scenarios\core_controller_demo.json
```

On Linux or macOS, use `.venv/bin/python` and `.venv/bin/jakelabs-beacon`. The base package has no runtime dependencies. The driver-free run and frame replay use only the standard library.

```powershell
.\.venv\Scripts\jakelabs-beacon.exe qa\scenarios\core_controller_demo.json --capture beacon-evidence
.\.venv\Scripts\jakelabs-beacon.exe qa\scenarios\core_controller_demo.json --replay beacon-evidence --json
.\.venv\Scripts\jakelabs-gametest.exe qa\scenarios\core_controller_demo.json --write-timeline demo-inputs.csv
.\.venv\Scripts\jakelabs-gametest.exe qa\scenarios\core_controller_demo.json --timeline demo-inputs.csv
```

Use new paths for evidence. The commands exit with 0 for pass, 1 for failure, and 2 for unverified evidence. The input scenario uses a simulated clock by default. The Beacon replay checks movement and activation from recorded pixels.

## Optional adapters

- Install `.[video]` for AVI capture and replay. Pass `--capture-avi <parent-directory>` to record the original rendered demo through the shared recording worker.
- On Windows, install `.[windows]` and use `--windows` for the live Beacon test. It requires an existing working ViGEmBus installation and an available XInput slot. Review [the upstream retirement notice](https://docs.nefarius.at/projects/ViGEm/End-of-Life/) before configuring a new machine. When installing the extra in PowerShell, set `$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = 'true'` for that shell so installation does not invoke a driver installer. Keep the demo window focused. The driver is external to the preview.

## Run the tests

From the preview source directory:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

The tests use synthetic data. They cover input timing and neutral release, recorded evidence, a failed gameplay objective, and invalid frame references.
