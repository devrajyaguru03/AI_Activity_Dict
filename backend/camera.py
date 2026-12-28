import os
from threading import Event, Thread, Lock
from time import monotonic
import config as cfg

os.environ["OPENCV_LOG_LEVEL"] = "SILENT"
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "-8"
import cv2


def connect(source: str):
    return cv2.VideoCapture(
        source,
        cv2.CAP_FFMPEG,
        [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 4000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 4000],
    )


def test(source: str) -> bool:
    try:
        capture = connect(source)
        try:
            return capture.isOpened() and capture.read()[0]
        finally:
            capture.release()
    except Exception:
        return False


class Camera:
    def __init__(self, row: dict):
        self.row = row
        self.status = "Connecting"
        self.stop = Event()
        self.latest = None
        self.preview: bytes | None = None
        self.lock = Lock()
        self.generation = 0
        self.frames = 0
        self.peaks = {}
        self.streaks = {}
        self.detection_error = ""
        self.last_frame = monotonic()
        self.thread = None
        if row["source_type"] == "ip":
            self.thread = Thread(target=self.run, daemon=True)
            self.thread.start()

    def receive(self, frame) -> None:
        with self.lock:
            if not self.stop.is_set():
                self.last_frame = monotonic()
                self.latest = (self.last_frame, frame, self.generation)
                self.status = "Online"

    def run(self) -> None:
        while not self.stop.is_set():
            capture = None
            try:
                capture = connect(self.row["source"])
                while capture.isOpened() and not self.stop.is_set():
                    ok, frame = capture.read()
                    if not ok:
                        break
                    self.receive(frame)
            except Exception:
                self.status = "Offline"
            finally:
                if capture is not None:
                    capture.release()
                with self.lock:
                    self.generation += 1
                    self.latest = None
                    self.preview = None
                    self.status = "Offline"
            if not self.stop.wait(cfg.RETRY):
                self.status = "Reconnecting"

    def take(self):
        with self.lock:
            item, self.latest = self.latest, None
            return item


active: dict[int, Camera] = {}
registry = Lock()


def running() -> list[Camera]:
    with registry:
        return list(active.values())


def start(row: dict) -> None:
    with registry:
        if row["id"] not in active:
            active[row["id"]] = Camera(row)


def stop(key: int) -> None:
    with registry:
        cam = active.pop(key, None)
    if cam:
        cam.stop.set()
        if cam.thread:
            cam.thread.join()
        with cam.lock:
            cam.latest = None
            cam.preview = None


def expire_webcams() -> None:
    # A closed tab cannot always send a stop request.
    with registry:
        for key, cam in list(active.items()):
            if cam.row["source_type"] == "usb" and monotonic() - cam.last_frame > 10:
                with cam.lock:
                    cam.stop.set()
                    cam.preview = None
                del active[key]
