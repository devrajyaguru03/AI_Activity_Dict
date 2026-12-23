# Backend

[Setup](../../README.md) · [Developer guide](../README.md)

## Where to make changes

| File | Responsibility |
| --- | --- |
| `auth.py` | Registration, sign-in, session validation and logout |
| `main.py` | Application startup and shutdown, origin checks, health and alert endpoints |
| `camera_routes.py` | Validate camera input, hide RTSP URLs and coordinate changes with running cameras |
| `camera.py` | RTSP connections, browser capture timeout and the latest frame per active camera |
| `worker.py` | Schedule cameras fairly and pass each new frame to the predictor |
| `detector.py` | Define the predictor contract and decide when an activity qualifies |
| `alerts.py` | Annotate, save, locate and delete JPEGs |
| `database.py` | SQLite schema and parameterized queries |
| `config.py` | Read and validate environment settings |

The authenticated `POST /api/cameras/{key}/frame` route accepts a single JPEG for an active browser camera owned by the session user. The worker consumes the latest frame from either capture method.

## Connecting a model

The backend calls `detector.load()` once during startup. If the local model fails to initialize, it returns `None` and camera management stays available. After a successful warmup it returns a callable accepting one OpenCV frame. The callable selects the highest-confidence box per configured activity, with pixel coordinates in left, top, right, bottom order. A frame without matches returns an empty dictionary. See [model setup](../../README.md#model-setup).

The worker keeps separate event state per camera. Every processed frame advances all configured activities, including missing ones. Call `recorded()` only after both the image and database row have been saved. This lets the next qualifying frame retry a failed save.

## Check changes

From `backend/`, run `uv run python -m unittest -v`. The API test uses a temporary database and a loopback port. Capture tests use a mock. These checks do not run a trained model or access a webcam.
