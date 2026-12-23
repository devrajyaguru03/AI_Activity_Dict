import { openWebcam, release } from "../useWebcam";
import { useState } from "react";
import { api, type Camera } from "../api";
import { X, Plug } from "lucide-react";
export default function CameraForm({
  camera,
  close,
  refresh,
}: {
  camera: Camera | null;
  close: () => void;
  refresh: () => void;
}) {
  const [type, setType] = useState(camera?.source_type || "usb");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const usb = type === "usb";
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [device, setDevice] = useState(
    camera?.source_type === "usb" ? camera.source : "default",
  );
  async function check(list: boolean) {
    setBusy(true);
    setMessage("");
    try {
      const stream = await openWebcam(list ? "default" : device);
      try {
        const inputs = (await navigator.mediaDevices.enumerateDevices()).filter(
          (d) => d.kind === "videoinput" && d.deviceId,
        );
        setDevices(inputs);
        if (list && !inputs.some((d) => d.deviceId === device))
          setDevice("default");
        setMessage(list ? "Choose a webcam below." : "Connection successful");
      } finally {
        release(stream);
      }
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function submit(form: HTMLFormElement, test: boolean) {
    const data = Object.fromEntries(new FormData(form));
    setBusy(true);
    setMessage("");
    try {
      if (test) {
        const result = await api<{ connected: boolean }>(
          "/cameras/test" + (camera ? "?camera_id=" + camera.id : ""),
          "POST",
          data,
        );
        setMessage(
          result.connected
            ? "Connection successful"
            : "Connection failed. Check the camera and source.",
        );
      } else {
        await api(
          camera ? "/cameras/" + camera.id : "/cameras",
          camera ? "PUT" : "POST",
          data,
        );
        refresh();
        close();
      }
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={(d) => {
        if (d && !d.open) d.showModal();
      }}
      onCancel={close}
      className="panel w-md p-6"
    >
      <div className="flex justify-between items-center">
        <h2>{camera ? "Edit" : "Add"} Camera</h2>
        <button title="Close" onClick={close}>
          <X />
        </button>
      </div>
      <form
        onChange={() => setMessage("")}
        onSubmit={(e) => {
          e.preventDefault();
          submit(e.currentTarget, false);
        }}
      >
        <fieldset disabled={busy}>
          <label>
            Camera Name
            <input
              required
              maxLength={100}
              name="name"
              defaultValue={camera?.name}
            />
          </label>
          <label>
            Camera Location
            <input
              required
              maxLength={150}
              name="location"
              defaultValue={camera?.location}
            />
          </label>
          <label>
            Camera Type
            <select
              name="source_type"
              value={type}
              onChange={(e) => setType(e.target.value as Camera["source_type"])}
            >
              <option value="usb">Local Webcam</option>
              <option value="ip">IP Camera</option>
            </select>
          </label>
          {usb ? (
            <>
              <button
                type="button"
                className="mt-4"
                onClick={() => check(true)}
              >
                Find webcams
              </button>
              <label>
                Select Webcam
                <select
                  name="source"
                  value={device}
                  onChange={(e) => setDevice(e.target.value)}
                >
                  <option value="default">Browser default webcam</option>
                  {device !== "default" &&
                    !devices.some((d) => d.deviceId === device) && (
                      <option value={device}>Saved webcam</option>
                    )}
                  {devices
                    .filter((d) => d.deviceId !== "default")
                    .map((d, i) => (
                      <option key={d.deviceId} value={d.deviceId}>
                        {d.label || "Camera " + (i + 1)}
                      </option>
                    ))}
                </select>
              </label>
              <p className="text-xs text-slate-500 mt-2">
                Keep this tab open during detection. Logging out or refreshing
                stops capture.
              </p>
            </>
          ) : (
            <label>
              RTSP URL
              <input
                type="password"
                autoComplete="off"
                required={camera?.source_type !== "ip"}
                name="source"
                placeholder={
                  camera?.source_type === "ip"
                    ? "Leave blank to keep saved URL"
                    : "rtsp://…"
                }
              />
            </label>
          )}
          <button
            type="button"
            className="mt-4"
            onClick={(e) =>
              usb ? check(false) : submit(e.currentTarget.form!, true)
            }
          >
            <Plug />
            Test Connection
          </button>
          <p role="status" className="mt-2">
            {busy ? "Working…" : message}
          </p>
          <div className="flex justify-end gap-2 mt-5">
            <button type="button" onClick={close}>
              Cancel
            </button>
            <button className="primary">Save</button>
          </div>
        </fieldset>
      </form>
    </dialog>
  );
}
