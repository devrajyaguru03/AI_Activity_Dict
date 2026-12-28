from pathlib import Path
from os import getenv
from math import isfinite
from dotenv import load_dotenv

ROOT = Path(__file__).parent.resolve()
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".env.example")


def number(key: str, kind=float, minimum=0, maximum=float("inf")):
    if getenv(key) is None:
        raise ValueError(f"Missing {key}")
    value = kind(getenv(key))
    if not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"Invalid {key}")
    return value


DB = ROOT / getenv("DATABASE_PATH")
IMAGES = ROOT / getenv("SNAPSHOT_DIR")
QUALITY = number("JPEG_QUALITY", int, 1, 100)
FPS = number("INFERENCE_FPS", float, 0.01)
LIVE_PREVIEW = getenv("LIVE_PREVIEW", "true").lower() in {"true", "on"}
FRAMES = number("CONFIRMATION_FRAMES", int, 1)
WINDOW = number("CONFIRMATION_WINDOW", int, FRAMES)
IOU = number("CONFIRMATION_IOU", maximum=1)
ACTIVITY_SIZE = number("ACTIVITY_IMAGE_SIZE", int, 1)
verification = getenv("PERSON_VERIFICATION_ENABLED", "").lower()
if verification not in {"true", "false"}:
    raise ValueError("PERSON_VERIFICATION_ENABLED must be true or false")
VERIFY = verification == "true"
PERSON_MODEL = ROOT / getenv("PERSON_MODEL_PATH")
PERSON_CONF = number("PERSON_CONFIDENCE_THRESHOLD", maximum=1)
PERSON_SIZE = number("PERSON_IMAGE_SIZE", int, 1)
COVERAGE = number("PERSON_MIN_COVERAGE", maximum=1)
AREA_RATIO = number("PERSON_MIN_AREA_RATIO", maximum=1)
RESET = number("EVENT_RESET_SECONDS")
COOLDOWN = number("ALERT_COOLDOWN_SECONDS")
RETRY = number("CAMERA_RECONNECT_SECONDS", float, 0.1)
MODEL = Path(getenv("MODEL_PATH"))
DEVICE = getenv("MODEL_DEVICE")
CLASSES = {
    s.strip().lower() for s in getenv("DETECTION_CLASSES").split(",") if s.strip()
}
HOST = getenv("HOST")
PORT = number("PORT", int, 1, 65535)
THRESHOLDS = {
    label: number(f"{label.upper()}_CONFIDENCE_THRESHOLD", maximum=1)
    for label in CLASSES
}

if HOST != "127.0.0.1" or DEVICE not in ("auto", "cpu", "mps") or not CLASSES:
    raise ValueError("Check HOST, MODEL_DEVICE and DETECTION_CLASSES")

HOST_COMPANY_NAME = "Host"
HOST_EMAIL = "admin123@gmail.com"
HOST_PASSWORD = "Admin@123"
SESSION_DURATION_HOURS = 24
