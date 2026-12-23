import type { useWebcam } from "../useWebcam";
import { Video, Play, Square, Pencil, Trash2 } from "lucide-react";
import { api, type Camera } from "../api";
import { useState } from "react";
export default function CameraList({
  webcam,
  rows,
  ready,
  edit,
  refresh,
}: {
  webcam: ReturnType<typeof useWebcam>;
  rows: Camera[];
  ready: boolean;
  edit: (c: Camera) => void;
  refresh: () => void;
}) {
  const [busy, setBusy] = useState(false);
  async function action(c: Camera, op: string) {
    if (!op && !confirm("Delete " + c.name + "? Saved alerts will be kept."))
      return;
    setBusy(true);
    try {
      if (c.source_type === "usb" && op === "/start") {
        await webcam.start(c);
      } else {
        if (webcam.id() === c.id) webcam.stop();
        await api("/cameras/" + c.id + op, op ? "POST" : "DELETE");
      }
      refresh();
    } catch (e) {
      alert(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="panel overflow-auto">
      <table className="w-full text-left">
        <thead>
          <tr>
            {["Name", "Location", "Type", "Status", "Actions"].map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.id}>
              <td className="font-semibold">
                {c.name}
                <div className="text-xs text-slate-500 font-normal">
                  ID {c.id}
                </div>
              </td>
              <td>{c.location}</td>
              <td>{c.source_type === "usb" ? "Webcam" : "IP"}</td>
              <td>
                <span className={"badge " + c.status}>
                  <i className="size-2 rounded-full bg-current" />
                  {c.status}
                </span>
                {c.diagnostics && <Diagnostics data={c.diagnostics} />}
              </td>
              <td>
                <div className="flex justify-end gap-2">
                  <button
                    disabled={busy || (!ready && !c.enabled)}
                    title={!ready && !c.enabled ? "Model not loaded" : ""}
                    onClick={() => action(c, c.enabled ? "/stop" : "/start")}
                  >
                    {c.enabled ? (
                      <>
                        <Square />
                        Stop
                      </>
                    ) : (
                      <>
                        <Play />
                        Start
                      </>
                    )}
                  </button>
                  <button
                    disabled={busy || (!!c.enabled && c.source_type === "usb")}
                    title={
                      c.enabled && c.source_type === "usb"
                        ? "Stop webcam to edit"
                        : "Edit"
                    }
                    onClick={() => edit(c)}
                  >
                    <Pencil />
                  </button>
                  <button
                    disabled={busy}
                    title="Delete camera"
                    className="danger"
                    onClick={() => action(c, "")}
                  >
                    <Trash2 />
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && (
        <div className="empty">
          <Video />
          <strong>No cameras added</strong>Add a webcam or IP camera to get
          started.
        </div>
      )}
    </div>
  );
}

function Diagnostics({ data }: { data: NonNullable<Camera["diagnostics"]> }) {
  return (
    <div className="mt-2 text-xs text-slate-600 leading-5">
      {data.frames} frames · Need {data.required} in a row
      {Object.entries(data.streaks).map(([label, count]) => (
        <div key={label}>
          <span className="capitalize">{label}</span> peak{" "}
          {data.peaks[label] != null
            ? (data.peaks[label] * 100).toFixed(1) + "%"
            : "—"}{" "}
          · Need ≥{Number((data.thresholds[label] * 100).toFixed(3))}% · Best run {count}
        </div>
      ))}
      {data.error && <p role="alert">{data.error}</p>}
    </div>
  );
}
