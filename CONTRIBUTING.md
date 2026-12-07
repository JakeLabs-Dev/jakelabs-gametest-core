# Contributing to GameTest Core

Try the [driver-free Beacon demo](README.md#try-the-beacon-demo) and share the result, even if all checks pass. For a reproducible problem or a feature idea, use the matching [GitHub issue template](https://github.com/JakeLabs-Dev/jakelabs-gametest-core/issues/new/choose).

- Use an original or synthetic fixture that reproduces the behavior independently of any commercial game.
- Add a focused regression when changing timing, controller cleanup, or evidence formats. State how the result was verified.
- Run the driver-free suite with `python -B -S -m unittest discover -v`.
- Describe optional hardware, platform, and dependency assumptions. Keep the base runner usable without them.
- Identify any third-party code or assets used and where their terms can be reviewed.

Core is licensed under [Apache 2.0](LICENSE).
