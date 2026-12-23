# AI Activity Detection

Run a Hug and Kiss detection dashboard locally on your Mac. React displays cameras and alerts. FastAPI runs the YOLO model and stores confirmed detections in SQLite and local JPEG files. Use only authorized cameras and consented footage. Review every AI prediction.

[Start](#start-the-app) · [Stop](#stop-the-app) · [Change the model](#model-setup) · [First installation](#first-installation) · [Camera setup](#camera-setup) · [Troubleshooting](#troubleshooting)

## Start the app

For the existing installation, open **two Terminal tabs** with Command + T. Run each block in its own tab. Leave both processes running. On another Mac, replace the project directory in the commands with your own.

### Terminal 1 — Backend

```sh
cd ~/Desktop/AI_Activity_Dict/backend
uv run uvicorn main:app --host 127.0.0.1 --port 8000
```

Wait for `Application startup complete`. The terminal should also show `YOLO ready on` with the selected device and class names. Use one worker so the app loads one model and starts one set of camera workers.

Open [Backend health](http://127.0.0.1:8000/api/health). A ready model returns `{"model_ready":true}`. If it returns false, you can still sign in and manage cameras. See [Model setup](#model-setup) to enable detection.

### Terminal 2 — Frontend

```sh
cd ~/Desktop/AI_Activity_Dict/frontend
npm run dev
```

Open **[http://localhost:5173](http://localhost:5173)**. Use this exact browser address for sign-in cookies, camera permissions and the allowed frontend origin. If the dashboard is already running, open it directly. Starting another copy will cause a port conflict.

### Sign in and start detection

1. Select **Sign Up** to register a company with a disposable email and password. Registration signs you in automatically. Returning users can choose **Sign In**.
2. For the predefined local demo, use **Host** with email `admin123@gmail.com` and password `Admin@123`. Host has the same ownership restrictions as any other account.
3. Check the company greeting and **Model Ready** indicator.
4. Choose an existing camera or [add a camera](#camera-setup). Click **Start**. Saving a camera alone leaves it disabled.
5. Wait for **Online** and an increasing processed-frame count. Confirmed predictions appear under **Detection Alerts**. Click a snapshot to enlarge it.

**Local demo only.** SQLite stores account passwords and RTSP credentials in plain text. Use disposable credentials, protect the data folder and keep the servers on localhost. Before any wider use, replace plain-text password storage with salted password hashing and remove fixed demo credentials.

Sessions last 24 hours. The browser holds an HttpOnly cookie and SQLite stores a hash of its random session token. Refresh restores a valid session. Ten failed logins within one minute temporarily block sign-in on this server.

## Stop the app

1. In the dashboard, click **Stop** on each camera you want to remain disabled. This matters for IP cameras because an enabled IP camera reconnects when the backend restarts.
2. Click **Logout** if you want to end your session, then close the dashboard tab.
3. In **Terminal 2** running Vite, press **Control + C** to stop the frontend.
4. In **Terminal 1** running Uvicorn, press **Control + C** to stop the backend. Wait for `Application shutdown complete` and the shell prompt.

Use Control, not Command. Stopping both processes preserves accounts, camera registrations, alerts and snapshots. To start again, repeat the [two startup commands](#start-the-app).

| Action | Browser webcam | IP camera |
| --- | --- | --- |
| Click **Stop** on that camera | Releases webcam | Stops capture and disables automatic restart |
| Refresh, close the tab or log out | Capture ends. Click **Start** again to resume | Continues while the backend runs |
| Stop only Vite | An already loaded tab can keep sending frames | Continues while the backend runs |
| Stop FastAPI | Inference ends. Stop capture in the browser too | Capture ends. Enabled cameras resume on backend startup |

### Stop the servers if you closed the original terminals

Open a new Terminal window on your Mac. From any directory, check which processes are listening on the frontend and backend ports.

```sh
lsof -nP -iTCP:5173 -sTCP:LISTEN
lsof -nP -iTCP:8000 -sTCP:LISTEN
```

If a port has no output, skip its stop command. Otherwise, check each process with `ps -p PID -o command=`, replacing `PID` with the number shown by `lsof`. **The commands below stop every listener on the selected port.** Run one only if all listeners on that port belong to this project.

**Stop the frontend (Vite on port 5173)**

```sh
kill -TERM $(lsof -tiTCP:5173 -sTCP:LISTEN)
```

**Stop the backend (Uvicorn on port 8000)**

```sh
kill -TERM $(lsof -tiTCP:8000 -sTCP:LISTEN)
```

Wait a few seconds and repeat the two `lsof` checks above. If neither returns a listener, both servers have stopped.

## Model setup

**For a compatible replacement model, edit only [backend/.env](backend/.env) and restart the backend.** Leave the frontend running. The path must include the full filename, including `.pt`. Use only trusted local weights.

### Replace or move a model

1. Stop active cameras. In Terminal 1, press **Control + C**.
2. Open `backend/.env` in your editor. On macOS, select the new file in Finder and press **Option + Command + C** to copy its full path.
3. Replace the existing `MODEL_PATH` line. For example, if the new file is named `best.pt` in your Downloads folder, use the following setting.

   ```dotenv
   MODEL_PATH="/Users/devrajyaguru/Downloads/best.pt"
   ```

   Replace the example with the real path. Keep quotes around paths with spaces. Avoid `~`, relative paths and folder-only paths. If you replaced the weights at the same path, just restart the backend.
4. Check the other two settings. Keep these values if the model detects Hug and Kiss.

   ```dotenv
   MODEL_DEVICE=auto
   DETECTION_CLASSES=hug,kiss
   ```

5. Save the file. In Terminal 1, verify what the backend actually reads.

   ```sh
   cd ~/Desktop/AI_Activity_Dict/backend
   uv run python -c 'import config as c; print(c.MODEL); print("Valid path:", c.MODEL.is_absolute() and c.MODEL.is_file() and c.MODEL.suffix.lower() == ".pt"); print("Classes:", sorted(c.CLASSES)); print("Confidence:", c.THRESHOLDS)'
   ```

   Expect `Valid path: True`. This checks the file location. Model compatibility is checked during startup.
6. Restart Terminal 1's server.

   ```sh
   uv run uvicorn main:app --host 127.0.0.1 --port 8000
   ```

7. Check the terminal for the loaded device and class names, then verify [model health](http://127.0.0.1:8000/api/health). Click **Start** on your webcam again. Confirm the frame count increases and test with representative consented footage. A successful warmup alone does not establish detection accuracy.

### Which changes require code edits?

| Change | What to edit |
| --- | --- |
| Model moved, renamed or replaced with compatible YOLO detection weights | `MODEL_PATH` in `backend/.env` |
| Model class IDs changed but names stayed the same | Nothing. IDs are read from the weights at startup |
| Labels changed, for example to hugging and kissing | Set `DETECTION_CLASSES=hugging,kissing` to match the actual labels. Set matching HUGGING_CONFIDENCE_THRESHOLD and KISSING_CONFIDENCE_THRESHOLD values too. Every configured label must exist. Matching ignores case |
| Force CPU inference | Set `MODEL_DEVICE=cpu`. Automatic mode tries supported Apple MPS and falls back to CPU if warmup fails |
| Adjust confidence, timing or confirmation | Edit the corresponding values in `backend/.env` and restart FastAPI |
| Switch to ONNX, classification, segmentation or a different prediction format | Adapt `load()` and output handling in [backend/detector.py](backend/detector.py). The current loader expects an Ultralytics object detection `.pt` model |

[backend/config.py](backend/config.py) reads settings at startup. Shell environment variables take precedence over `backend/.env`. [backend/.env.example](backend/.env.example) provides fallback values. If the old path still appears, run `unset MODEL_PATH` in the backend terminal and repeat the path check. Keep a record of your previous working path so you can restore it if needed.

## First installation

Skip this section for an already configured project. The commands assume macOS with Python 3.13, uv, Node.js 22.12+ and npm. Dependency installation may require internet access. Supply your own trained model separately.

```sh
cd ~/Desktop/AI_Activity_Dict/backend
uv sync --locked
cp -n .env.example .env
```

The `-n` flag preserves an existing `.env`. Configure the [model path](#model-setup) before starting detection. SQLite and the snapshot directory initialize automatically when FastAPI starts.

```sh
cd ~/Desktop/AI_Activity_Dict/frontend
npm ci
```

Follow [Start the app](#start-the-app). You do not need to repeat dependency installation for ordinary restarts or model path changes.

## Camera setup

### Browser webcam

1. Click **Add Camera**. Enter a name and location, then select **Local Webcam**.
2. Click **Find webcams**, grant browser camera permission and choose a device. **Browser default webcam** uses the current browser's default device.
3. Click **Test Connection** to check access. Click **Save**, then **Start**.
4. Keep the dashboard open. Use **Stop** before changing the device through **Edit → Find webcams**.

Each registration gets its own SQLite camera ID. Different companies can register the same physical webcam. This local demo allows one active browser webcam at a time across accounts. After an unexpected tab closure, allow up to ten seconds for the previous capture to expire. Older registrations with numeric indexes use the browser default until edited.

### IP camera

1. Choose **IP Camera** and enter the complete RTSP URL supplied by the camera manufacturer, including its stream path.
2. Click **Test Connection**, **Save**, then **Start**. The backend connects through OpenCV and retries disconnected cameras.
3. Leave the RTSP field blank when editing to retain its saved value. The registered host, port and path stay reserved to that account.

## How a frame becomes an alert

1. The browser sends video-only JPEG frames to the authenticated local API at up to five per second, one upload at a time. For IP cameras, a backend thread reads RTSP directly.
2. The backend keeps only the latest frame per active camera. A shared worker runs one loaded YOLO model across cameras.
3. For each activity, the worker checks confidence across consecutive distinct frames. **Peak** shows the highest observed score. **Best run** shows how many qualifying frames occurred in a row.
4. On confirmation, the backend annotates the exact frame with the box, activity and confidence. It saves the JPEG in the owner's folder and records its relative path and metadata in SQLite.
5. A continuous event produces one alert. Another alert requires an absence long enough to reset the event, an elapsed cooldown and fresh confirmation. Each camera and activity has separate state.
6. The dashboard polls alerts every two seconds and camera status every five seconds. It displays UTC timestamps in local time. No continuous video is recorded.

### Detection settings

Set each activity’s minimum score in `backend/.env` and restart the backend. Use the uppercase model label followed by `_CONFIDENCE_THRESHOLD` and a value from 0 to 1. Lower thresholds can increase false alerts.

| Setting | Template value | Meaning |
| --- | --- | --- |
| `KISS_CONFIDENCE_THRESHOLD` | `0.685` | Minimum kiss score (68.5%) |
| `HUG_CONFIDENCE_THRESHOLD` | `0.45` | Minimum hug score (45%) |
| `INFERENCE_FPS` | `5` | Maximum processing rate per camera. Browser upload is separately capped near 5 FPS |
| `CONFIRMATION_FRAMES` | `3` | Consecutive qualifying frames needed |
| `ALERT_COOLDOWN_SECONDS` | `15` | Minimum interval after a saved event |
| `EVENT_RESET_SECONDS` | `3` | Required absence before a continuous event resets |
| `CAMERA_RECONNECT_SECONDS` | `5` | Delay before retrying an IP camera |
| `JPEG_QUALITY` | `90` | Saved JPEG quality, from 1 to 100 |
| `DATABASE_PATH` | `data/app.db` | SQLite path relative to the backend directory |
| `SNAPSHOT_DIR` | `data/snapshots` | Image directory relative to the backend directory |

## Data and project files

| Location | Contents |
| --- | --- |
| `backend/data/app.db` | SQLite tables for users, sessions, cameras and alerts |
| `backend/data/snapshots/user_<id>/` | Annotated JPEGs for one account |
| `backend/main.py`, `auth.py`, `camera_routes.py` | Startup, sessions, ownership checks and HTTP endpoints |
| `backend/camera.py`, `worker.py`, `detector.py` | Capture, scheduling, model loading and event confirmation |
| `backend/alerts.py`, `database.py` | Image handling and SQL operations |
| `frontend/src/` | Dashboard, authentication forms, webcam hook and polling |
| [Developer guide](docs/README.md) | Backend and frontend file maps |

Deleting a camera preserves historical alerts and images. Deleting an alert removes its JPEG and database row. For a consistent backup, stop the backend first and copy the database and snapshots together to a private location. Protect `.env`, the database and the model weights. Changing a storage path does not move existing data.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Address already in use | Check the two ports in [Stop the app](#stop-the-app). Reuse the running app or stop the verified old process |
| Cannot reach backend or sign-in fails after refresh | Check [health](http://127.0.0.1:8000/api/health), use `http://localhost:5173` and allow cookies. Keep the documented ports |
| Model Not Loaded | Run the path check, read Terminal 1 for missing labels or incompatible weights, then try `MODEL_DEVICE=cpu` if MPS fails |
| Webcam denied or missing | Allow camera access for the browser in macOS **System Settings → Privacy & Security → Camera** and the site's permission settings. Close competing camera apps and run **Find webcams** again |
| Offline or zero frames | Check camera permission, the open dashboard tab and model status. For IP cameras, verify connectivity, credentials and the full RTSP path |
| Online but no alerts | Compare **Peak** and **Best run** against the configured threshold and confirmation count. A single high score is insufficient. Check the backend terminal for inference or snapshot errors |
| Snapshot save failed | Check disk space and write access to the configured data folder. A failed JPEG write prevents alert insertion |
| Startup reports records without owners | Preserve the database. Decide which account should own each record before migrating |

## Developer checks

Run these independently of normal startup. The backend tests use temporary storage and simulated capture. The frontend build checks TypeScript and bundles the UI. Neither check measures model accuracy.

```sh
cd ~/Desktop/AI_Activity_Dict/backend
uv run python -m unittest -v
cd ../frontend
npm run build
```
