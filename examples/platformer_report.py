"""Bundle the platformer jump regression as a portable bug report."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from examples.platformer_game import JUMP, PALETTE, Platformer, level_shapes
from examples.platformer_test import SPEC_PATH, capture_run


FPS = 24
FRAMES_PER_TICK = 5
WIDTH, HEIGHT = 1000, 570
GAME_SOURCE = Path(__file__).with_name("platformer_game.py")


def first_failure(frames):
    """Return the first observed fall and its position in the replay clip."""
    for index, frame in enumerate(frames):
        if frame["fell"]:
            return {
                "check": "Avoid falling",
                "elapsed_ms": frame["elapsed_ms"],
                "video_seconds": round(index * FRAMES_PER_TICK / FPS, 3),
                "buttons": frame["buttons"],
                "left_stick": frame["left_stick"],
            }
    raise ValueError("The run did not record a fall.")


def render_clip(path, frames, ffmpeg):
    import cv2
    import numpy as np

    def color(hex_value):
        return tuple(bytes.fromhex(hex_value.lstrip("#"))[::-1])

    colors = {name: color(value) for name, value in PALETTE.items()}
    background = color("#172326")
    panel = color("#26383b")
    muted = color("#b4c5c8")
    white, accent = colors["player"], colors["trim"]
    font = cv2.FONT_HERSHEY_SIMPLEX

    def label(image, text, x, y, size=0.65, paint=white):
        cv2.putText(image, text, (x, y), font, size, paint, 1, cv2.LINE_AA)

    def frame_image(state):
        image = np.full((HEIGHT, WIDTH, 3), background, dtype=np.uint8)
        label(image, "JakeLabs GameTest Core", 28, 52, 1.1, accent)
        label(image, "Platformer / broken-jump build", 30, 97, 0.76)
        shapes = level_shapes(**{key: state[key] for key in ("x", "height", "crouching", "fell", "finished")})
        for left, top, right, bottom, shade in shapes:
            cv2.rectangle(image, (30 + left * 3, 119 + top * 3),
                          (30 + right * 3 - 1, 119 + bottom * 3 - 1), colors[shade], cv2.FILLED)
        cv2.rectangle(image, (772, 119), (970, 467), panel, cv2.FILLED)
        label(image, "Controller", 790, 160, 0.75)
        horizontal, vertical = state["left_stick"]
        cv2.circle(image, (845, 235), 38, background, cv2.FILLED, cv2.LINE_AA)
        cv2.circle(image, (845 + round(17 * horizontal), 235 - round(17 * vertical)), 14,
                   accent if horizontal or vertical else muted, cv2.FILLED, cv2.LINE_AA)
        pressed = JUMP in state["buttons"]
        cv2.circle(image, (919, 278), 23, accent if pressed else background, cv2.FILLED, cv2.LINE_AA)
        label(image, "A", 911, 285, 0.7, background if pressed else white)
        label(image, "Jump held" if pressed else "Jump released", 790, 332, 0.55, accent if pressed else muted)
        label(image, f'Test time  {state["elapsed_ms"]} ms', 790, 433, 0.52, muted)
        if state["fell"]:
            label(image, "FAIL / The player fell while Jump was held.", 29, 523, 0.92, colors["failure"])
        else:
            label(image, "Replay of observed game state and submitted controls", 29, 523, 0.74, muted)
        return image

    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
        "-pixel_format", "bgr24", "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", str(FPS),
        "-i", "pipe:0", "-an", "-c:v", "libopenh264", "-b:v", "2100k",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for state in frames:
            image = frame_image(state).tobytes()
            repeats = FPS * 3 if state["fell"] else FRAMES_PER_TICK
            for _ in range(repeats):
                encoder.stdin.write(image)
            if state["fell"]:
                break
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("Could not encode the gameplay clip.")
    subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-f", "null", "-"],
                   check=True, stdout=subprocess.DEVNULL)


def report_html(failure, report):
    case = report["case"]
    revision = report["revision"]
    elapsed = failure["elapsed_ms"]
    video_seconds = failure["video_seconds"]
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>JakeLabs bug report · Jump ignored</title>
<style>
body {{ background:#172326;color:#e4eeef;font:18px/1.5 'Segoe UI',sans-serif;margin:0 }}
main {{ max-width:920px;margin:0 auto;padding:32px }}
h1,h2,p {{ margin:0 0 12px }}
small,a {{ color:#48d8c5 }}
section {{ background:#26383b;padding:20px;border-radius:14px;margin:20px 0 }}
video {{ width:100%;display:block;border-radius:12px }}
.bad {{ color:#ffb38a }} code {{ overflow-wrap:anywhere }}
</style>
<main>
<small>JakeLabs GameTest Core · {case} r{revision}</small>
<h1>Jump input ignored near the gap</h1>
<p class="bad">FAIL · First observed failure at {elapsed} ms test time.</p>
<video controls preload="metadata" src="replay.mp4"></video>
<p><a href="replay.mp4#t={video_seconds}">Jump to failure at {video_seconds:.3f} s in the clip</a>.</p>
<section><h2>Expected</h2><p>The player jumps and lands across the gap.</p>
<h2>Observed</h2><p>The player falls into the gap while the left stick is held right and Jump is pressed. All 11 controller transitions matched.</p></section>
<section><h2>Reproduce</h2>
<p>From the Core checkout, run <code>python -m examples.platformer_test --no-jump</code>.
To reproduce manually, start <code>python platformer_game.py --no-jump</code> with Python and Tk.
Walk right and press Space before the gap.</p>
<p><a href="controller-trace.json">Controller and game trace</a> ·
<a href="controller-scenario.json">Exact input scenario</a> · <a href="platformer_game.py">Playable game source</a></p>
</section>
</main></html>
"""


def export_report(destination, ffmpeg):
    run = capture_run(Platformer(ignore_jump=True))
    report, frames = run["report"], run["frames"]
    checks = {check["name"]: check["status"] for check in report["checks"]}
    if report["status"] != "FAIL" or checks["Controller timeline"] != "PASS":
        raise RuntimeError("Expected a gameplay failure with matching input states.")
    failure = first_failure(frames)
    if JUMP not in failure["buttons"]:
        raise RuntimeError("The replay did not observe Jump at the failure.")
    run["first_failure"] = failure
    with TemporaryDirectory() as temp:
        clip = Path(temp) / "replay.mp4"
        render_clip(clip, frames, ffmpeg)
        with ZipFile(destination, "x", compression=ZIP_DEFLATED) as bundle:
            bundle.write(clip, arcname="replay.mp4")
            bundle.write(SPEC_PATH, arcname="controller-scenario.json")
            bundle.write(GAME_SOURCE, arcname="platformer_game.py")
            bundle.write(GAME_SOURCE.with_name("platformer_input.py"), arcname="platformer_input.py")
            for name in ("LICENSE", "NOTICE"):
                bundle.write(GAME_SOURCE.parents[1] / name, arcname=name)
            bundle.writestr("controller-trace.json", json.dumps(run, indent=2) + "\n")
            bundle.writestr("report.html", report_html(failure, report))
    return failure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="Path for a new bug report ZIP")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg with libopenh264 support")
    args = parser.parse_args()
    try:
        failure = export_report(args.destination, args.ffmpeg)
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"Could not export report: {exc}\n")
    print(f"Saved {args.destination}. First observed failure: {failure['elapsed_ms']} ms.")


if __name__ == "__main__":
    main()
