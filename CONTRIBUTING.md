# Contributing to GameTest Core

This preview is for private review. Coordinate patches with the project owner through the existing private project channel.

- Use an original or synthetic fixture that reproduces the behavior independently of any commercial game.
- Add a focused regression when changing timing, controller cleanup, or evidence formats. State how the result was verified.
- Run the driver-free test suite with `python -m unittest discover -v`.
- Describe optional hardware, platform, and dependency assumptions. Keep the base runner usable without them.
- Identify any third-party code or assets used and where their terms can be reviewed.

Core is licensed under [Apache 2.0](LICENSE). Public contribution workflows await the maintainer's approval.
