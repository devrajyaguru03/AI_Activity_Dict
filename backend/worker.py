import logging
from threading import Event
from time import monotonic

import camera
import alerts
import config as cfg
from detector import Predictor, confirmed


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
        shutdown.wait(0.01)
