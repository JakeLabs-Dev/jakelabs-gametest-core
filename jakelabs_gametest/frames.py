"""Read a raw frame by the filename and frame index in a session timeline."""

from pathlib import Path, PureWindowsPath


def frame_reference(folder, reference):
    filename, separator, index = reference.rpartition('#')
    if (not separator or not index.isascii() or not index.isdecimal()
            or not filename or filename in ('.', '..')
            or Path(filename).name != filename or PureWindowsPath(filename).name != filename):
        raise ValueError(f'Invalid gameplay frame reference {reference}')
    folder = Path(folder).resolve()
    path = folder / filename
    if path.resolve().parent != folder:
        raise ValueError(f'Frame reference leaves the evidence folder: {reference}')
    return path, int(index)


def read_indexed_frame(folder, reference, decode):
    path, index = frame_reference(folder, reference)
    return decode(path, index)


def frame_link(folder, reference):
    path, index = frame_reference(folder, reference)
    return f'{path}#frame={index}'


def read_avi_frame(path, index):
    if path.suffix.lower() != '.avi':
        raise ValueError(f'Expected an AVI recording: {path.name}')
    import cv2

    capture = cv2.VideoCapture(str(path))
    try:
        capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, raw = capture.read()
    finally:
        capture.release()
    if not ok:
        raise ValueError(f'Cannot read {path.name}#{index}')
    return raw
