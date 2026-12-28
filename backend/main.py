from contextlib import asynccontextmanager
from threading import Event, Thread
from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
import camera
from auth import CurrentUser, router as auth_router
import alerts
import database as db
import detector
from camera_routes import router as camera_router
from worker import run
import config as cfg

origin = "http://localhost:5173"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    predict = detector.load()
    app.state.ready = predict is not None
    shutdown = Event()
    if predict:
        for row in db.enabled_cameras():
            if row["source_type"] == "ip":
                camera.start(row)
            else:
                db.enable(row["id"], False, row["user_id"])
        thread = Thread(target=run, args=(predict, shutdown))
        thread.start()
    try:
        yield
    finally:
        shutdown.set()
        for cam in camera.running():
            camera.stop(cam.row["id"])
        if predict:
            thread.join()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(auth_router)
app.include_router(camera_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def local(request, call_next):
    if (
        request.method not in ("GET", "OPTIONS")
        and request.headers.get("origin") != origin
    ):
        return JSONResponse({"detail": "Invalid origin"}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Check the supplied fields."}, 422)


@app.get("/api/health")
def health():
    return {"model_ready": app.state.ready, "live_preview": cfg.LIVE_PREVIEW}


@app.get("/api/alerts")
def history(user: CurrentUser, limit: int = Query(12, ge=1)):
    rows = db.alerts(limit + 1, user["id"])
    return {"items": rows[:limit], "more": len(rows) > limit}


@app.get("/api/alerts/{key}/snapshot")
def snapshot(key: int, user: CurrentUser):
    path = alerts.path_for(key, user["id"])
    if not path or not path.is_file():
        raise HTTPException(404, "Snapshot unavailable.")
    return FileResponse(path)


@app.delete("/api/alerts/{key}")
def delete(key: int, user: CurrentUser):
    try:
        if not alerts.delete(key, user["id"]):
            raise HTTPException(404, "Alert unavailable.")
    except OSError:
        raise HTTPException(
            500, "Cannot delete snapshot. Check folder permissions."
        ) from None
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=cfg.HOST, port=cfg.PORT)
