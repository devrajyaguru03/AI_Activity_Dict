from datetime import datetime, UTC
from pathlib import Path
from uuid import uuid4
import re
import cv2
import config as cfg
import database as db


def save(row: dict, frame, activity: str, score: float, box: tuple) -> None:
    timestamp = datetime.now(UTC).isoformat()
    image = frame.copy()
    x, y, right, bottom = map(int, box)
    color = (40, 220, 80)
    cv2.rectangle(image, (x, y), (right, bottom), color, 3)
    cv2.putText(
        image,
        f"{activity.title()} {score:.0%}",
        (max(x, 0), max(24, y - 7)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        color,
        2,
    )
    slug = re.sub(r"[^a-z0-9_-]", "_", activity)
    folder = cfg.IMAGES / f"user_{row['user_id']}"
    if folder.is_symlink():
        raise OSError("Invalid snapshot directory")
    folder.mkdir(exist_ok=True)
    path = folder / f"camera_{row['id']}_{slug}_{uuid4().hex}.jpg"
    try:
        if not cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, cfg.QUALITY]):
            raise OSError("JPEG write failed")
        db.add_alert(
            row, activity, score, path.relative_to(cfg.IMAGES).as_posix(), timestamp
        )
    except Exception:
        path.unlink(missing_ok=True)
        raise


def path_for(key: int, owner: int) -> Path | None:
    rows = db.snapshot(key, owner)
    if rows:
        name = rows[0]["snapshot_path"]
        path = cfg.IMAGES / name
        folder = cfg.IMAGES / f"user_{owner}"
        if (
            path.parent == folder
            and path.suffix == ".jpg"
            and not folder.is_symlink()
            and not path.is_symlink()
            and path.resolve().parent == folder.resolve()
        ):
            return path
    return None


def delete(key: int, owner: int) -> bool:
    path = path_for(key, owner)
    if not path:
        return False
    path.unlink(missing_ok=True)
    db.remove_alert(key, owner)
    return True
