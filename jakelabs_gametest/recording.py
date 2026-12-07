"""Threaded session recording from a caller-supplied BGR frame source."""
import csv
from datetime import datetime
from queue import Empty, SimpleQueue
import threading
import time

from .telemetry import TIMELINE_EVENT, encode_event


class SessionRecorder:
    fps = 8

    def __init__(self, parent, *, frame_source):
        # The factory runs on the worker and yields a callable returning BGR
        # frames. StopIteration ends capture. A temporary error pauses it.
        self.frame_source = frame_source
        self.folder = parent / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.start_time = time.monotonic()
        self.events = SimpleQueue()
        self.finished = threading.Event()
        self.state = 'Starting recording'
        self.thread = threading.Thread(target=self.run, daemon=True)

    def event(self, kind, detail):
        if self.thread.is_alive():
            self.events.put((time.monotonic() - self.start_time, kind, detail))

    def telemetry(self, kind, **fields):
        self.event(TIMELINE_EVENT, (kind, fields))

    def close(self):
        self.finished.set()
        self.thread.join()

    def flush_events(self, rows):
        while True:
            try:
                elapsed, kind, detail = self.events.get_nowait()
            except Empty:
                return
            if kind == TIMELINE_EVENT:
                detail = encode_event(*detail)
            rows.writerow((f'{elapsed:.3f}', kind, detail))

    def run(self):
        writer = None
        try:
            import cv2

            self.folder.mkdir(parents=True, exist_ok=False)
            with (self.folder / 'timeline.csv').open('w', newline='', encoding='utf-8') as log:
                rows = csv.writer(log)
                rows.writerow(('elapsed_seconds', 'event', 'detail'))
                segment = frame_number = 0
                size = previous_error = None
                with self.frame_source() as capture:
                    while not self.finished.is_set():
                        tick = time.monotonic()
                        elapsed = tick - self.start_time
                        self.flush_events(rows)
                        try:
                            frame = capture()
                        except StopIteration:
                            break
                        except Exception as exc:
                            error = str(exc)
                            if error != previous_error:
                                rows.writerow((f'{elapsed:.3f}', 'capture paused', error))
                            previous_error = error
                            self.state = 'Recording paused: ' + error
                            if writer:
                                writer.release()
                                writer = None
                        else:
                            h, w = frame.shape[:2]
                            ratio = min(1, 960 / w, 540 / h)
                            dims = (int(w * ratio) // 2 * 2, int(h * ratio) // 2 * 2)
                            if writer is None or dims != size or frame_number >= 60 * self.fps:
                                if writer:
                                    writer.release()
                                segment += 1
                                filename = f'game-{segment:04}.avi'
                                writer = cv2.VideoWriter(str(self.folder / filename), cv2.VideoWriter_fourcc(*'MJPG'), self.fps, dims)
                                if not writer.isOpened():
                                    raise OSError('Could not open MJPEG video file')
                                size, frame_number = dims, 0
                            writer.write(cv2.resize(frame, dims, interpolation=cv2.INTER_AREA))
                            rows.writerow((f'{elapsed:.3f}', 'frame', f'{filename}#{frame_number}'))
                            frame_number += 1
                            previous_error = None
                            self.state = 'Recording game'
                        log.flush()
                        interval = .5 if previous_error else 1 / self.fps
                        self.finished.wait(max(0, interval - (time.monotonic() - tick)))
                if writer:
                    writer.release()
                    writer = None
                self.flush_events(rows)
                rows.writerow((f'{time.monotonic()-self.start_time:.3f}', 'session closed', ''))
        except Exception as exc:
            self.state = 'Session recording failed: ' + str(exc)
        finally:
            if writer:
                writer.release()
