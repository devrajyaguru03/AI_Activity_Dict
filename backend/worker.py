import logging
from threading import Event
from time import monotonic

import camera
import alerts
import config as cfg
from detector import Match, Predictor, confirmed
import cv2


def preview_jpeg(frame, matches: dict[str, Match]) -> bytes | None:
    height, width = frame.shape[:2]
    scale = min(1, 640 / width)
    if width > 640:
        image = cv2.resize(frame, (640, max(1, round(height * scale))))
    else:
        image = frame.copy() if matches else frame
    for label, (score, box) in matches.items():
        x, y, right, bottom = (round(v * scale) for v in box)
        cv2.rectangle(image, (x, y), (right, bottom), (0, 220, 120), 2)
        text = f"{label} {score:.0%}"
        font = cv2.FONT_HERSHEY_SIMPLEX
        length = cv2.getTextSize(text, font, 0.5, 1)[0][0]
        left = max(0, min(x, image.shape[1] - length - 6))
        baseline = max(16, y - 5)
        cv2.rectangle(image, (left, baseline - 16), (left + length + 6, baseline + 4), (0, 0, 0), -1)
        cv2.putText(image, text, (left + 3, baseline), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return jpeg.tobytes() if ok else None


def run(predict: Predictor, shutdown: Event) -> None:
    states = {}
    due = {}
    while not shutdown.is_set():
        camera.expire_webcams()
        cameras = camera.running()
        for old in states.keys() - set(cameras):
            del states[old], due[old]
        for cam in cameras:
            if shutdown.is_set():
                return
            if monotonic() < due.get(cam, 0):
                continue
            item = cam.take()
            if item is None:
                continue
            now, frame, generation = item
            due[cam] = monotonic() + 1 / cfg.FPS
            if cam not in states or states[cam][0] != generation:
                states[cam] = (generation, {})
            events = states[cam][1]
            matches = None
            try:
                stage = "Inference"
                matches = predict(frame)
                with cam.lock:
                    if cam.stop.is_set() or cam.generation != generation:
                        continue
                    cam.frames += 1
                    for label, (score, _) in matches.items():
                        cam.peaks[label] = max(score, cam.peaks.get(label, 0))
                    stage = "Saving alert"
                    for label, match, event in confirmed(events, matches, now):
                        alerts.save(cam.row, frame, label, *match)
                        cam.streaks[label] = max(event.count, cam.streaks.get(label, 0))
                        event.recorded(now)
                    for label, state in events.items():
                        cam.streaks[label] = max(state.count, cam.streaks.get(label, 0))
            except Exception:
                if stage == "Inference":
                    list(confirmed(events, {}, now))
                cam.detection_error = f"{stage} failed during this session"
                logging.exception(
                    "Inference or snapshot failed for camera %d", cam.row["id"]
                )

            if not cfg.LIVE_PREVIEW:
                continue
            preview = None
            if matches is not None:
                try:
                    preview = preview_jpeg(frame, matches)
                except Exception:
                    logging.exception("Preview failed for camera %d", cam.row["id"])
            with cam.lock:
                if not cam.stop.is_set() and cam.generation == generation:
                    cam.preview = preview
        shutdown.wait(0.01)
