import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from threading import Thread
from time import sleep
import uvicorn
import main
import numpy as np
from detector import Activity, confirmed
import database as db
import config as cfg
import alerts
import camera


class Tests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(cfg, "LIVE_PREVIEW", True))

    def test_preview_disabled(self):
        from threading import Event
        import worker

        cam = camera.Camera(dict(id=1, source_type="usb"))
        cam.receive(np.zeros((30, 40, 3), dtype=np.uint8))
        done = Event()

        def predict(frame):
            done.set()
            return {"hug": (0.99, (1, 2, 20, 25))}

        with (
            patch.multiple(cfg, LIVE_PREVIEW=False, FRAMES=1),
            patch.object(camera, "running", return_value=[cam]),
            patch.object(worker, "preview_jpeg") as encode,
            patch.object(alerts, "save") as save,
        ):
            worker.run(predict, done)
            encode.assert_not_called()
            save.assert_called_once()
            self.assertIsNone(cam.preview)

    def test_model_boxes(self):
        boxes = [
            [1, 2, 3, 4, 0.6, 8],
            [2, 3, 4, 5, 0.9, 8],
            [1, 2, 3, 4, 0.4, 3],
            [1, 2, 3, 4, 0.99, 1],
        ]
        result = main.detector.best_matches(boxes, {8: "hug", 3: "kiss"}, 0.5)
        self.assertEqual(result, {"hug": (0.9, (2, 3, 4, 5))})

    def test_pair_geometry(self):
        valid = main.detector.valid_pair
        box = (0, 0, 200, 200)
        left = (10, 10, 70, 180)
        right = (55, 15, 120, 190)
        far = (130, 10, 190, 180)
        for people in ([], [left], [left, far], [left, (11, 10, 71, 180)],
                       [left, (55, 20, 70, 60)], [left, (50, -120, 110, 40)],
                       [(0, 0, 60, 80), (50, 100, 110, 190)]):
            self.assertFalse(valid(box, people))
        self.assertTrue(valid(box, [far, left, right]))

    def test_conditional_verification(self):
        detect = Mock(return_value=[(0, 0, 60, 100), (45, 0, 100, 100)])
        labels = {0: "hug", 1: "kiss"}
        select = main.detector.best_matches
        rows = [[0, 0, 100, 100, 0.3, 0]]
        select(rows, labels, 0.05, detect)
        detect.assert_not_called()
        rows.extend([[200, 0, 300, 100, 0.99, 0], [0, 0, 100, 100, 0.8, 0],
                     [0, 0, 100, 100, 0.9, 1]])
        matches = select(rows, labels, 0.05, detect)
        detect.assert_called_once()
        self.assertEqual(matches["hug"][0], 0.8)
        self.assertEqual(matches["kiss"][0], 0.9)

    def test_verifier_failure(self):
        activity = Mock(task="detect")
        activity.names = {0: "hug", 1: "kiss"}
        result = Mock()
        result.boxes.data.cpu.return_value.tolist.return_value = [[0, 0, 100, 100, 0.99, 0]]
        activity.predict.return_value = [result]
        person = Mock(task="detect")
        person.names = {0: "person"}
        person.predict.side_effect = RuntimeError("verification unavailable")
        module = Mock()
        module.YOLO.side_effect = [activity, person]
        path = Mock()
        path.suffix = ".pt"
        with (
            patch.multiple(cfg, MODEL=path, PERSON_MODEL=path, VERIFY=True, DEVICE="cpu"),
            patch.dict("sys.modules", {"torch": Mock(), "ultralytics": module}),
            patch.dict("os.environ"),
            self.assertLogs(level="ERROR"),
        ):
            predict = main.detector.load()
            self.assertEqual(predict(np.zeros((100, 100, 3), dtype=np.uint8)), {})
            self.assertEqual(module.YOLO.call_count, 2)
            self.assertEqual(person.predict.call_args.kwargs["classes"], [0])

    def test_location_window(self):
        a, b = (0, 0, 100, 100), (200, 0, 300, 100)
        for frames, expected in [
            ([a, a], True), ([a, None, a], True), ([a, b, a], True),
            ([a, None, b], False), ([a, a, None], False),
            ([a, None, None, a], False), ([a, (20, 0, 120, 100)], True),
        ]:
            event = Activity()
            self.assertEqual([event.confirm(box, i / 5) for i, box in enumerate(frames)][-1], expected)

    def test_previews(self):
        from threading import Event
        import worker

        cams = [camera.Camera(dict(id=i, source_type="usb")) for i in range(3)]
        frame = np.zeros((480, 960, 3), dtype=np.uint8)
        for cam in cams:
            cam.receive(frame)
        done = Event()

        def predict(image):
            if cams[1].frames:
                # Disconnect while the last prediction is in flight.
                cams[2].generation += 1
                done.set()
            return {} if cams[0].frames else {"hug": (0.1, (30, 40, 200, 300))}

        with (
            patch.object(camera, "running", return_value=cams),
            patch.object(alerts, "save") as save,
            patch.object(worker, "preview_jpeg", wraps=worker.preview_jpeg) as encode,
        ):
            worker.run(predict, done)
            save.assert_not_called()
            self.assertEqual(encode.call_count, 2)
        self.assertFalse(frame.any())
        annotated, clean = [
            camera.cv2.imdecode(np.frombuffer(cam.preview, np.uint8), 1)
            for cam in cams[:2]
        ]
        self.assertEqual(annotated.shape, (320, 640, 3))
        self.assertTrue(annotated.any())
        self.assertFalse(clean.any())
        self.assertIsNone(cams[2].preview)

    def test_worker_storage(self):
        from threading import Event, Lock
        import worker

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.multiple(
                cfg,
                DB=Path(folder) / "app.db",
                IMAGES=Path(folder) / "images",
                FRAMES=3,
                THRESHOLDS={"hug": 0.45, "kiss": 0.685},
                CLASSES={"hug", "kiss"},
                FPS=100,
            ),
        ):
            db.init()
            owner = db.user_by_email(cfg.HOST_EMAIL)["id"]
            db.save(("Test", "Room", "usb", "0"), None, owner)
            done = Event()
            frame = np.zeros((120, 180, 3), dtype=np.uint8)
            cam = Mock(
                row=db.cameras(owner)[0],
                lock=Lock(),
                frames=0,
                stop=Event(),
                peaks={},
                streaks={},
                generation=0,
                take=lambda: (1 + cam.frames, frame, cam.generation),
            )

            def predict(image):
                if cam.frames >= 3:
                    done.set()
                return {"hug": (0.8, (10, 20, 80, 90)), "kiss": (0.2, (5, 6, 7, 8))}

            with (
                patch.object(camera, "running", return_value=[cam]),
                patch.object(worker, "preview_jpeg", side_effect=RuntimeError),
                self.assertLogs(level="ERROR"),
            ):
                worker.run(predict, done)
            self.assertEqual([r["activity"] for r in db.alerts(10, owner)], ["hug"])
            self.assertTrue(alerts.path_for(1, owner).is_file())
            self.assertEqual(cam.streaks, {"hug": 3, "kiss": 0})

    def test_event(self):
        with patch.multiple(cfg, FRAMES=3, RESET=3, COOLDOWN=15):
            box = (0, 0, 10, 10)
            event = Activity()
            hits = []
            for t in range(41):
                if event.confirm(box if t not in range(32, 36) else None, t):
                    hits.append(t)
                    event.recorded(t)
            self.assertEqual(hits, [2, 38])
            event.confirm(None, 41)
            event.confirm(None, 44)
            self.assertFalse(event.confirm(box, 45))
            self.assertFalse(event.confirm(box, 53))
            self.assertFalse(event.confirm(box, 54))
            self.assertTrue(event.confirm(box, 55))

    def test_independent_activities(self):
        events = {}
        box = (0, 0, 10, 10)
        with patch.multiple(
            cfg,
            CLASSES={"hug", "kiss"},
            FRAMES=2,
            THRESHOLDS={"hug": 0.45, "kiss": 0.685},
        ):
            first = {"hug": (0.45, box), "kiss": (0.684, box)}
            both = {"hug": (0.9, box), "kiss": (0.685, box)}
            self.assertEqual(list(confirmed(events, first, 0)), [])
            hits = list(confirmed(events, both, 1))
            self.assertEqual([hit[0] for hit in hits], ["hug"])
            hits[0][2].recorded(1)
            self.assertEqual([hit[0] for hit in confirmed(events, both, 2)], ["kiss"])
            self.assertEqual(list(confirmed({}, both, 2)), [])

    def test_legacy_guard(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.multiple(
                cfg, DB=Path(folder) / "app.db", IMAGES=Path(folder) / "images"
            ),
        ):
            db.query("CREATE TABLE cameras(id INTEGER PRIMARY KEY)")
            db.query("INSERT INTO cameras VALUES(7)")
            with self.assertRaisesRegex(RuntimeError, "owner"):
                db.init()
            self.assertEqual(db.query("SELECT * FROM cameras"), [{"id": 7}])
            db.query("DELETE FROM cameras")
            db.init()
            self.assertIn(
                "user_id", [r["name"] for r in db.query("PRAGMA table_info(cameras)")]
            )
            db.query("UPDATE users SET company_name='Unexpected'")
            with self.assertRaisesRegex(RuntimeError, "conflicts"):
                db.init()

    def test_api(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.multiple(
                cfg, DB=Path(folder) / "app.db", IMAGES=Path(folder) / "images"
            ),
            patch.object(main.detector, "load", return_value=None),
        ):
            server = uvicorn.Server(
                uvicorn.Config(main.app, host="127.0.0.1", port=0, log_level="error")
            )
            thread = Thread(target=server.run)
            thread.start()
            try:
                for _ in range(200):
                    if server.started:
                        break
                    sleep(0.01)
                self.assertTrue(server.started)
                port = server.servers[0].sockets[0].getsockname()[1]

                cookie = ""

                def call(path, method="GET", data=None, status=200, origin=main.origin):
                    nonlocal cookie
                    req = Request(
                        f"http://127.0.0.1:{port}/api/" + path,
                        method=method,
                        data=data
                        if isinstance(data, bytes)
                        else json.dumps(data).encode()
                        if data
                        else None,
                        headers={
                            "Content-Type": "image/jpeg"
                            if isinstance(data, bytes)
                            else "application/json",
                            "Origin": origin,
                            "Cookie": cookie,
                        },
                    )
                    try:
                        response = urlopen(req, timeout=4)
                    except HTTPError as exc:
                        response = exc
                    with response:
                        self.assertEqual(response.status, status, path)
                        header = response.headers.get("Set-Cookie")
                        if header:
                            self.assertIn("HttpOnly", header)
                            self.assertIn("SameSite=lax", header)
                            cookie = header.split(";")[0]
                        body = response.read()
                        if path.endswith("/preview"):
                            self.assertIn("no-store", response.headers["Cache-Control"])
                        if status == 204:
                            return
                        if response.headers.get_content_type() == "image/jpeg":
                            return body
                        self.assertNotIn(b"secret", body)
                        return json.loads(body)

                call("cameras/3/preview", status=401)
                self.assertFalse(call("health")["model_ready"])
                call("cameras", status=401)
                call("alerts", status=401)
                call("auth/me", status=401)
                host = dict(email=cfg.HOST_EMAIL, password=cfg.HOST_PASSWORD)
                account = call("auth/login", "POST", host)
                self.assertEqual(account["company_name"], cfg.HOST_COMPANY_NAME)
                self.assertEqual(set(account), {"company_name", "id", "email"})
                owner = account["id"]
                old = cookie
                call("auth/logout", "POST")
                self.assertNotEqual(cookie, old)
                cookie = old
                call("auth/me", status=401)
                self.assertEqual(call("auth/login", "POST", host), account)
                host_cookie = cookie
                password = " Demo#123 "
                info = dict(
                    company_name=" Example ",
                    email=" TEST@example.com ",
                    password=password,
                    confirm_password=password,
                )
                for change in [
                    dict(company_name=" "),
                    dict(email="oops"),
                    dict(password="weak", confirm_password="weak"),
                    dict(confirm_password="bad"),
                ]:
                    call("auth/signup", "POST", dict(info, **change), 422)
                call("auth/signup", "POST", dict(info, email=cfg.HOST_EMAIL), 409)
                cookie = ""
                a = call("auth/signup", "POST", info)
                self.assertEqual(call("auth/me"), a)
                self.assertEqual(a["company_name"], "Example")
                stored = db.user_by_email("test@example.com")
                self.assertEqual(stored["password"], password)
                self.assertNotIn("confirm_password", stored)
                call("auth/signup", "POST", dict(info, email=a["email"]), 409)
                call("auth/logout", "POST")
                for email, pwd in [
                    (a["email"], password.lower()),
                    ("unknown@example.com", password),
                ]:
                    call("auth/login", "POST", dict(email=email, password=pwd), 401)
                call("auth/login", "POST", dict(email=a["email"], password=password))
                a_cookie = cookie
                cookie = ""
                b = call("auth/signup", "POST", dict(info, email="other@example.com"))
                b_cookie = cookie
                cookie = host_cookie
                data = dict(
                    name="Test",
                    location="Room",
                    source_type="ip",
                    source="rtsp://user:secret@localhost/stream",
                )
                call("cameras", "POST", data, 403, "https://example.org")
                call("cameras", "POST", dict(data, name=""), 422)
                call("cameras", "POST", data)
                self.assertEqual(call("cameras")[0]["source"], "")
                call("cameras/1", "PUT", dict(data, source="", name="Edited"))
                db.init()
                row = db.cameras(owner)[0]
                self.assertEqual(row["source"], data["source"])
                call("cameras/1/start", "POST", status=409)
                call("cameras/1/stop", "POST")
                frame = np.zeros((100, 200, 3), dtype=np.uint8)
                args = (row, frame, "hug", 0.95, (10, 30, 90, 90))
                with patch.object(db, "add_alert", side_effect=RuntimeError):
                    self.assertRaises(RuntimeError, alerts.save, *args)
                self.assertEqual(list(cfg.IMAGES.rglob("*.jpg")), [])
                with patch.object(camera, "connect", return_value=None):
                    main.app.state.ready = True
                    call("cameras/1/start", "POST")
                    call("auth/logout", "POST")
                    self.assertEqual(camera.running()[0].row["user_id"], owner)
                    self.assertEqual(db.enabled_cameras()[0]["id"], row["id"])
                    alerts.save(*args)
                    self.assertEqual(call("auth/login", "POST", host), account)
                    host_cookie = cookie
                    call("cameras/1/stop", "POST")
                    main.app.state.ready = False
                db.init()
                self.assertTrue(alerts.path_for(1, owner).exists())
                self.assertEqual(call("auth/me"), account)
                self.assertEqual(
                    len(
                        db.query(
                            "SELECT id FROM users WHERE email=?", (cfg.HOST_EMAIL,)
                        )
                    ),
                    1,
                )
                for cookie in [a_cookie, b_cookie]:
                    self.assertEqual(call("cameras"), [])
                    self.assertEqual(call("alerts")["items"], [])
                    call("cameras/1", "PUT", data, 404)
                    call("cameras/1", "DELETE", status=404)
                    call("cameras/1/start", "POST", status=404)
                    call("cameras/1/stop", "POST", status=404)
                    call("cameras/test?camera_id=1", "POST", data, 404)
                    call("cameras/test", "POST", data, 404)
                    call("alerts/1/snapshot", status=404)
                    call("alerts/1", "DELETE", status=404)
                call(
                    "cameras",
                    "POST",
                    dict(data, source_type="usb", source="default", user_id=owner),
                )
                camera_b = db.cameras(b["id"])[0]
                alerts.save(camera_b, *args[1:])
                self.assertEqual(
                    alerts.path_for(2, b["id"]).parent.name, f"user_{b['id']}"
                )
                cookie = host_cookie
                call("alerts/2/snapshot", status=404)
                call("cameras/2/stop", "POST", status=404)
                call("cameras", "POST", dict(data, source_type="usb", source="default"))
                main.app.state.ready = True
                call("cameras/3/start", "POST")
                frame = camera.cv2.imencode(
                    ".jpg", np.zeros((30, 40, 3), dtype=np.uint8)
                )[1].tobytes()
                call("cameras/3/frame", "POST", b"broken", 422)
                call("cameras/3/frame", "POST", frame)
                self.assertEqual(call("cameras")[1]["status"], "Online")
                self.assertEqual(camera.running()[0].take()[1].shape, (30, 40, 3))
                cam = camera.running()[0]
                call("cameras/3/preview", status=204)
                cam.preview = frame
                self.assertEqual(call("cameras/3/preview"), frame)
                self.assertTrue(call("health")["live_preview"])
                with patch.object(cfg, "LIVE_PREVIEW", False):
                    self.assertFalse(call("health")["live_preview"])
                    call("cameras/3/preview", status=204)
                cookie = b_cookie
                call("cameras/3/preview", status=404)
                call("cameras/3/frame", "POST", frame, 404)
                call("cameras/2/start", "POST", status=409)
                camera.running()[0].last_frame -= 11
                camera.expire_webcams()
                self.assertIsNone(cam.preview)
                call("cameras/2/start", "POST")
                cam = camera.running()[0]
                cam.preview = frame
                call("cameras/2/stop", "POST")
                self.assertIsNone(cam.preview)
                call("cameras/2/preview", status=404)
                call("cameras/2/frame", "POST", frame, 404)
                main.app.state.ready = False
                cookie = a_cookie
                call("alerts/2/snapshot", status=404)
                call("cameras/2", "DELETE", status=404)
                cookie = b_cookie
                call("alerts/2", "DELETE")
                db.query(
                    "UPDATE sessions SET expires_at=? WHERE user_id=?",
                    ("2000", b["id"]),
                )
                call("auth/me", status=401)
                cookie = host_cookie
                call("cameras/1", "DELETE")
                alert = call("alerts")["items"][0]
                self.assertIsNone(alert["camera_id"])
                self.assertEqual(alert["camera_name"], "Edited")
                self.assertTrue(call("alerts/1/snapshot").startswith(b"\xff\xd8"))
                call("alerts/1", "DELETE")
                self.assertEqual(list(cfg.IMAGES.rglob("*.jpg")), [])
                self.assertEqual(call("alerts")["items"], [])
                import auth

                with patch.object(auth, "failures", auth.deque()):
                    for _ in range(10):
                        call("auth/login", "POST", dict(host, password="wrong"), 401)
                    call("auth/login", "POST", host, 429)
            finally:
                server.should_exit = True
                thread.join()

    def test_capture(self):
        from unittest.mock import MagicMock

        capture = MagicMock()
        capture.isOpened.return_value = True
        capture.read.side_effect = [(True, 1), (True, 2), (False, None)]
        with (
            patch.object(camera, "connect", return_value=capture),
            patch.object(cfg, "RETRY", 0.01),
        ):
            camera.start(dict(id=99, source="rtsp://localhost/test", source_type="ip"))
            try:
                for _ in range(100):
                    if capture.release.call_count >= 2:
                        break
                    sleep(0.01)
                self.assertGreaterEqual(capture.release.call_count, 2)
            finally:
                camera.stop(99)
