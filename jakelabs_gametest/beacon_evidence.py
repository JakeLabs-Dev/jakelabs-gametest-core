"""Render original Beacon frames and check the game state from the saved pixels."""

from contextlib import contextmanager
import csv
import math

from .frames import read_avi_frame, read_indexed_frame


WIDTH = 48
HEIGHT = 48
HEADER = f'P6\n{WIDTH} {HEIGHT}\n255\n'.encode('ascii')
BOARD = bytes((21, 27, 36))
PLAYER = bytes((229, 243, 255))
BEACON_OFF = bytes((131, 93, 32))
BEACON_ON = bytes((217, 152, 57))
EXIT = bytes((36, 103, 89))
CELL_CENTERS = {(0, 0): (12, 12), (1, 0): (35, 12), (1, 1): (35, 35), (0, 1): (12, 35)}


def render(position, beacon_lit):
    frame = bytearray(BOARD * (WIDTH * HEIGHT))

    def square(cx, cy, radius, color):
        for y in range(cy - radius, cy + radius + 1):
            first = (y * WIDTH + cx - radius) * 3
            frame[first:first + 3 * (2 * radius + 1)] = color * (2 * radius + 1)

    square(35, 12, 9, BEACON_ON if beacon_lit else BEACON_OFF)
    square(35, 35, 9, EXIT)
    square(*CELL_CENTERS[position], 3, PLAYER)
    return bytes(frame)


def read_ppm(path, index):
    if path.suffix.lower() != '.ppm' or index != 0:
        raise ValueError(f'Invalid Beacon frame {path.name}#{index}')
    with path.open('rb') as stream:
        header = stream.read(len(HEADER))
        pixels = stream.read(WIDTH * HEIGHT * 3 + 1)
    if header != HEADER or len(pixels) != WIDTH * HEIGHT * 3:
        raise ValueError(f'Incomplete or invalid Beacon image: {path.name}')
    return pixels


class BeaconCapture:
    """Store changed rendered frames using the existing session timeline envelope."""

    def __init__(self, folder):
        folder.mkdir()
        self.folder = folder
        self.entries = []
        self.previous = None
        self.last_sample = 0

    def sample(self, elapsed_ms, game):
        self.last_sample = elapsed_ms
        frame = render(game.position, game.beacon_lit)
        if frame == self.previous:
            return
        name = f'frame-{len(self.entries):04d}.ppm'
        (self.folder / name).write_bytes(HEADER + frame)
        self.entries.append((f'{elapsed_ms / 1000:.3f}', 'frame', f'{name}#0'))
        self.previous = frame

    def finish(self):
        with (self.folder / 'timeline.csv').open('x', encoding='utf-8', newline='') as stream:
            rows = csv.writer(stream)
            rows.writerow(('elapsed_seconds', 'event', 'detail'))
            rows.writerows(self.entries)
            rows.writerow((f'{self.last_sample / 1000:.3f}', 'session closed', ''))


class RenderedBeaconSource:
    """Supply the original demo's changed frames through the live recorder interface."""

    def __init__(self):
        self.frames = []

    def sample(self, elapsed_ms, game):
        frame = render(game.position, game.beacon_lit)
        if not self.frames or self.frames[-1] != frame:
            self.frames.append(frame)

    @contextmanager
    def open(self):
        import numpy as np

        frames = iter(self.frames)

        def capture():
            pixels = np.frombuffer(next(frames), dtype=np.uint8).reshape(HEIGHT, WIDTH, 3)
            return pixels[:, :, ::-1].copy()

        yield capture

    def record(self, parent):
        from .recording import SessionRecorder

        recorder = SessionRecorder(parent, frame_source=self.open)
        recorder.thread.start()
        recorder.thread.join(timeout=5)
        if recorder.thread.is_alive():
            recorder.finished.set()
            raise RuntimeError('The demo recording did not finalize in five seconds.')
        if recorder.state.startswith('Session recording failed'):
            raise RuntimeError(recorder.state)
        return recorder.folder


def decode(path, index):
    if path.suffix.lower() == '.ppm':
        return read_ppm(path, index)
    frame = read_avi_frame(path, index)
    if frame.shape != (HEIGHT, WIDTH, 3):
        raise ValueError(f'Unexpected dimensions for Beacon recording: {path.name}')
    return frame[:, :, ::-1].tobytes()


def replay(folder):
    positions = []
    lit_at_exit = False
    lit_at_beacon = False
    last_event = None
    last_frame = None
    previous_time = -1
    with (folder / 'timeline.csv').open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            last_event = row['event']
            if last_event != 'frame':
                continue
            stamp = float(row['elapsed_seconds'])
            if not math.isfinite(stamp) or stamp < 0 or stamp < previous_time:
                raise ValueError('Frame timestamps must be finite, nonnegative, and ordered.')
            previous_time = stamp
            reference = row['detail']
            frame = read_indexed_frame(folder, reference, decode)
            last_frame = reference
            position, beacon_lit = observe_pixels(frame)
            if not positions or positions[-1] != position:
                positions.append(position)
            if position == (1, 0) and beacon_lit:
                lit_at_beacon = True
            lit_at_exit = position == (1, 1) and beacon_lit and lit_at_beacon
    if last_event != 'session closed' or last_frame is None:
        raise ValueError('A finalized recording with readable Beacon frames is required.')

    moved = positions == [(0, 0), (1, 0), (1, 1)]
    checks = {
        'Recorded movement': ('PASS', 'Frames show both moves in order.') if moved
                             else ('FAIL', f'Frames show route {positions}.'),
        'Recorded beacon and exit': ('PASS', 'Frames show beacon activation before the player reaches the exit.')
                                    if lit_at_exit else ('FAIL', 'Frames do not establish beacon activation followed by exit arrival.'),
    }
    return checks, {'timeline': 'timeline.csv', 'final_frame': last_frame}


def observe_pixels(frame):
    def pixel(x, y):
        offset = (y * WIDTH + x) * 3
        return frame[offset:offset + 3]

    def matches(actual, target):
        # AVI uses MJPEG. Sample inside each marker and allow compression drift.
        return all(abs(a - b) <= 22 for a, b in zip(actual, target))

    markers = [point for point, (x, y) in CELL_CENTERS.items() if matches(pixel(x, y), PLAYER)]
    beacon = pixel(28, 12)
    if len(markers) != 1 or not any(matches(beacon, color) for color in (BEACON_OFF, BEACON_ON)):
        raise ValueError('Could not locate a unique player and the beacon in the recorded frame.')
    return markers[0], matches(beacon, BEACON_ON)
