import logging
import os
from collections.abc import Callable, Iterator
from collections import deque
from dataclasses import dataclass, field
from itertools import combinations
from threading import Lock

import config as cfg

type Box = tuple[int, int, int, int]
type Match = tuple[float, Box]
type Predictor = Callable[[object], dict[str, Match]]


def area(box: Box) -> int:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def intersection(a: Box, b: Box) -> int:
    return area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def iou(a: Box, b: Box) -> float:
    overlap = intersection(a, b)
    return overlap / max(1, area(a) + area(b) - overlap)


def valid_pair(activity: Box, people: list[Box]) -> bool:
    nearby = [
        p for p in people
        if area(p) and intersection(activity, p) >= cfg.COVERAGE * area(p)
    ]
    for a, b in combinations(nearby, 2):
        small, large = sorted((area(a), area(b)))
        if small < cfg.AREA_RATIO * large:
            continue
        width = (a[2] - a[0] + b[2] - b[0]) / 2
        height = min(a[3] - a[1], b[3] - b[1])
        dx = abs(a[0] + a[2] - b[0] - b[2]) / 2
        dy = abs(a[1] + a[3] - b[1] - b[3]) / 2
        vertical = min(a[3], b[3]) - max(a[1], b[1])
        if dx > 1.2 * width or vertical < 0.3 * height:
            continue
        # Allow overlapping bodies, excluding nearly identical detections.
        if dx < 0.1 * width and dy < 0.1 * height and iou(a, b) >= 0.85:
            continue
        return True
    return False


@dataclass
class Activity:
    count: int = 0
    active: bool = False
    absent_since: float | None = None
    next_allowed: float = 0

    history: deque[Box | None] = field(default_factory=lambda: deque(maxlen=cfg.WINDOW))

    def confirm(self, box: Box | None, now: float) -> bool:
        if box is None:
            self.history.append(None)
            self.count = 0
            if self.absent_since is None:
                self.absent_since = now
            if now - self.absent_since >= cfg.RESET:
                self.active = False
                self.history.clear()
            return False
        self.absent_since = None
        if self.active or now < self.next_allowed:
            return False
        self.history.append(box)
        self.count = sum(
            past is not None and iou(past, box) >= cfg.IOU for past in self.history
        )
        return self.count >= cfg.FRAMES

    def recorded(self, now: float) -> None:
        self.history.clear()
        self.active = True
        self.next_allowed = now + cfg.COOLDOWN
        self.count = 0


def confirmed(
    events: dict[str, Activity], matches: dict[str, Match], now: float
) -> Iterator[tuple[str, Match, Activity]]:
    """Advance one camera's events. The caller marks successful saves as recorded."""
    for label in cfg.CLASSES:
        event = events.setdefault(label, Activity())
        match = matches.get(label)
        if match is None or not cfg.THRESHOLDS[label] <= match[0] <= 1:
            event.confirm(None, now)
        elif event.confirm(match[1], now):
            yield label, match, event


def best_matches(
    boxes, labels: dict[int, str], minimum: float,
    detect_people: Callable[[], list[Box]] | None = None,
) -> dict[str, Match]:
    matches = {}
    people = None
    for x1, y1, x2, y2, score, index in boxes:
        label = labels.get(int(index))
        if label is None or not minimum <= score <= 1:
            continue
        box = (int(x1), int(y1), int(x2), int(y2))
        if not area(box):
            continue
        if detect_people is not None and score >= cfg.THRESHOLDS[label]:
            if people is None:
                people = detect_people()
            if not valid_pair(box, people):
                continue
        if label not in matches or score > matches[label][0]:
            matches[label] = (score, box)
    return matches


def load() -> Predictor | None:
    path = cfg.MODEL
    if not path.is_absolute() or path.suffix.lower() != ".pt" or not path.is_file():
        logging.warning("Set MODEL_PATH to an existing absolute .pt file.")
        return None

    os.environ.update(YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false",
                      YOLO_CONFIG_DIR=str(cfg.ROOT / "data" / "ultralytics"))
    try:
        import numpy as np
        import torch
        from ultralytics import YOLO

        model = YOLO(str(path))
        if model.task != "detect":
            raise ValueError("Expected a YOLO object detection model.")
        labels = {
            index: name.strip().lower()
            for index, name in model.names.items()
            if name.strip().lower() in cfg.CLASSES
        }
        missing = cfg.CLASSES.difference(labels.values())
        if missing:
            raise ValueError(f"Model lacks configured classes: {sorted(missing)}")

        mps = torch.backends.mps.is_available()
        if cfg.DEVICE == "mps" and not mps:
            raise RuntimeError("MPS unavailable. Set MODEL_DEVICE=auto or cpu.")
        device = "mps" if mps and cfg.DEVICE != "cpu" else "cpu"

        # Include weak candidates for diagnostics. confirmed() enforces the alert threshold.
        minimum = min(0.05, *cfg.THRESHOLDS.values())

        person = None
        if cfg.VERIFY:
            if not cfg.PERSON_MODEL.is_file():
                raise FileNotFoundError(cfg.PERSON_MODEL)
            person = YOLO(str(cfg.PERSON_MODEL))
            if person.task != "detect" or person.names[0].lower() != "person":
                raise ValueError("Expected a detector with person at class 0")

        inference_lock = Lock()

        def infer(network, frame, classes, confidence, size):
            nonlocal device

            def run():
                result = network.predict(
                    source=frame, device=device, classes=classes, imgsz=size,
                    conf=confidence, save=False, verbose=False,
                )[0]
                return result.boxes.data.cpu().tolist()

            try:
                return run()
            except Exception:
                if cfg.DEVICE != "auto" or device != "mps":
                    raise
                logging.exception("MPS inference failed. Retrying on CPU.")
                device = "cpu"
                model.to(device)
                if person is not None:
                    person.to(device)
                return run()

        def predict(frame) -> dict[str, Match]:
            def detect_people():
                try:
                    rows = infer(person, frame, [0], cfg.PERSON_CONF, cfg.PERSON_SIZE)
                    return [tuple(map(int, row[:4])) for row in rows]
                except Exception:
                    logging.exception("Person verification failed. Suppressing alerts.")
                    return []

            with inference_lock:
                rows = infer(model, frame, list(labels), minimum, cfg.ACTIVITY_SIZE)
                verify = detect_people if person is not None else None
                return best_matches(rows, labels, minimum, verify)

        predict(np.zeros((480, 640, 3), dtype=np.uint8))
        logging.getLogger("uvicorn.error").info("YOLO ready on %s: %s", device, labels)
        return predict
    except Exception:
        logging.exception("Could not initialize YOLO. Detection disabled.")
        return None
