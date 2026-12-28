from threading import Lock
from io import BytesIO
from PIL import Image
import numpy as np
from starlette.concurrency import run_in_threadpool
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

import camera
from auth import CurrentUser
import config as cfg
import database as db

router = APIRouter(prefix="/api/cameras")
changes = Lock()


class Source(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    source_type: Literal["usb", "ip"]
    source: str = Field(default="", max_length=2048)

    def resolve(self, old: dict | None = None) -> str:
        if self.source_type == "usb":
            if not self.source:
                raise HTTPException(422, "Select a webcam.")
            return self.source
        if not self.source and old and old["source_type"] == "ip":
            return old["source"]
        try:
            url = urlsplit(self.source)
            if (
                url.scheme == "rtsp"
                and url.hostname
                and url.port != 0
                and not any(ord(c) <= 32 for c in self.source)
            ):
                return self.source
        except ValueError:
            pass
        raise HTTPException(422, "Enter a valid RTSP URL.")


class Details(Source):
    name: str = Field(min_length=1, max_length=100)
    location: str = Field(min_length=1, max_length=150)


def find(key: int, user: dict) -> dict:
    row = db.get_camera(key, user["id"])
    if row is not None:
        return row
    raise HTTPException(404, "Camera not found.")


@router.get("")
def cameras(user: CurrentUser):
    active = {c.row["id"]: c for c in camera.running()}
    rows = db.cameras(user["id"])
    for row in rows:
        if row["source_type"] == "ip":
            row["source"] = ""
        cam = active.get(row["id"])
        if row["source_type"] == "usb":
            row["enabled"] = int(cam is not None)
            if row["source"].isdecimal():
                row["source"] = "default"
        row["status"] = cam.status if cam else "Disabled"
        if cam:
            row["diagnostics"] = {
                "frames": cam.frames,
                "peaks": cam.peaks.copy(),
                "streaks": cam.streaks.copy(),
                "thresholds": cfg.THRESHOLDS,
                "required": cfg.FRAMES,
                "error": cam.detection_error,
            }
    return rows


def source_key(source: str):
    url = urlsplit(source)
    return url.hostname.rstrip("."), url.port or 554, url.path.rstrip("/")


def available(source: str, user: dict, key: int | None = None) -> None:
    for other in db.sources():
        if (
            other["source_type"] == "ip"
            and other["id"] != key
            and source_key(other["source"]) == source_key(source)
        ):
            if other["user_id"] != user["id"]:
                raise HTTPException(404, "Camera not found.")
            raise HTTPException(409, "Camera source already configured.")


@router.post("/test")
def test(data: Source, user: CurrentUser, camera_id: int | None = None):
    with changes:
        old = find(camera_id, user) if camera_id is not None else None
        if data.source_type == "usb":
            raise HTTPException(422, "Test webcams in your browser.")
        source = data.resolve(old)
        available(source, user, camera_id)
        for cam in camera.running():
            if cam.row["id"] == camera_id and cam.row["source"] == source:
                return {"connected": cam.status == "Online"}
        return {"connected": camera.test(source)}


@router.post("")
def create(data: Details, user: CurrentUser):
    with changes:
        source = data.resolve()
        if data.source_type == "ip":
            available(source, user)
        db.save((data.name, data.location, data.source_type, source), None, user["id"])
    return {"ok": True}


@router.put("/{key}")
def update(key: int, data: Details, request: Request, user: CurrentUser):
    with changes:
        source = data.resolve(find(key, user))
        if data.source_type == "ip":
            available(source, user, key)
        camera.stop(key)
        if data.source_type == "usb":
            db.enable(key, False, user["id"])
        db.save((data.name, data.location, data.source_type, source), key, user["id"])
        row = find(key, user)
        if row["enabled"] and request.app.state.ready:
            camera.start(row)
    return {"ok": True}


@router.delete("/{key}")
def remove(key: int, user: CurrentUser):
    with changes:
        find(key, user)
        camera.stop(key)
        db.remove_camera(key, user["id"])
    return {"ok": True}


@router.post("/{key}/start")
def start(key: int, request: Request, user: CurrentUser):
    with changes:
        row = find(key, user)
        if not request.app.state.ready:
            raise HTTPException(409, "Model not loaded.")
        if row["source_type"] == "usb":
            for cam in camera.running():
                if cam.row["source_type"] == "usb":
                    raise HTTPException(
                        409,
                        "A webcam is already active. Stop it or wait 10 seconds after closing its tab.",
                    )
        else:
            db.enable(key, True, user["id"])
        camera.start(row)
    return {"ok": True}


@router.post("/{key}/stop")
def stop(key: int, user: CurrentUser):
    with changes:
        find(key, user)
        db.enable(key, False, user["id"])
        camera.stop(key)
    return {"ok": True}


@router.get("/{key}/preview")
def preview(key: int, user: CurrentUser):
    if not cfg.LIVE_PREVIEW:
        return Response(status_code=204)
    with camera.registry:
        cam = camera.active.get(key)
    if cam is None or cam.row["user_id"] != user["id"]:
        raise HTTPException(404, "Camera not found.")
    with cam.lock:
        if cam.stop.is_set() or cam.status != "Online" or cam.preview is None:
            return Response(status_code=204)
        return Response(cam.preview, media_type="image/jpeg")


def receive_jpeg(cam: camera.Camera, data: bytes):
    try:
        with Image.open(BytesIO(data), formats=["JPEG"]) as image:
            if image.width > 1280 or image.height > 1280:
                raise HTTPException(413, "Frame dimensions too large.")
            frame = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "Invalid JPEG frame.") from None
    cam.receive(frame)


@router.post("/{key}/frame")
async def upload(key: int, request: Request, user: CurrentUser):
    cam = next(
        (
            c
            for c in camera.running()
            if c.row["id"] == key
            and c.row["user_id"] == user["id"]
            and c.row["source_type"] == "usb"
        ),
        None,
    )
    if cam is None:
        raise HTTPException(404, "Webcam isn't running. Start it again.")
    if request.headers.get("content-type") != "image/jpeg":
        raise HTTPException(415, "Expected a JPEG frame.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 2_000_000:
            raise HTTPException(413, "Frame too large.")
        data.extend(chunk)
    await run_in_threadpool(receive_jpeg, cam, data)
    return {"ok": True}
