import logging
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import config as cfg

type Match = tuple[float, tuple[int, int, int, int]]
type Predictor = Callable[[object], dict[str, Match]]


@dataclass
class Activity:
    count: int = 0
    active: bool = False
    absent_since: float | None = None
    next_allowed: float = 0

    def confirm(self, present: bool, now: float) -> bool:
        if not present:
            self.count = 0
            if self.absent_since is None:
                self.absent_since = now
            if now - self.absent_since >= cfg.RESET:
                self.active = False
            return False
        self.absent_since = None
        if self.active or now < self.next_allowed:
            return False
        self.count += 1
        return self.count >= cfg.FRAMES

    def recorded(self, now: float) -> None:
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
            event.confirm(False, now)
        elif event.confirm(True, now):
            yield label, match, event


def best_matches(boxes, labels: dict[int, str], minimum: float) -> dict[str, Match]:
    matches = {}
    for x1, y1, x2, y2, score, index in boxes:
        label = labels.get(int(index))
        if label is None or not minimum <= score <= 1:
            continue
        if label not in matches or score > matches[label][0]:
            matches[label] = (score, (int(x1), int(y1), int(x2), int(y2)))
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

        def predict(frame) -> dict[str, Match]:
            result = model.predict(
                source=frame, device=device, classes=list(labels),
                conf=minimum, save=False, verbose=False,
            )[0]
            return best_matches(result.boxes.data.cpu().tolist(), labels, minimum)

        sample = np.zeros((480, 640, 3), dtype=np.uint8)
        try:
            predict(sample)
        except Exception:
            if cfg.DEVICE != "auto" or device != "mps":
                raise
            logging.warning("MPS inference failed. Retrying on CPU.")
            device = "cpu"
            model.to(device)
            predict(sample)
        logging.getLogger("uvicorn.error").info("YOLO ready on %s: %s", device, labels)
        return predict
    except Exception:
        logging.exception("Could not initialize YOLO. Detection disabled.")
        return None
