import { useEffect, useRef, useState } from "react";
import { request, type Camera } from "../api";

function Preview({ camera }: { camera: Camera }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [message, setMessage] = useState("Loading preview…");

  useEffect(() => {
    let timer: number | undefined;
    let pending: AbortController | undefined;

    async function refresh() {
      if (pending || document.hidden) return;
      const controller = new AbortController();
      pending = controller;
      try {
        const response = await request(
          `/cameras/${camera.id}/preview`, "GET", undefined, controller.signal,
        );
        if (response.status === 204) {
          setMessage("Preview unavailable");
          return;
        }
        const bitmap = await createImageBitmap(await response.blob());
        try {
          const target = canvas.current;
          if (!target || controller.signal.aborted) return;
          if (target.width !== bitmap.width) target.width = bitmap.width;
          if (target.height !== bitmap.height) target.height = bitmap.height;
          target.getContext("2d")!.drawImage(bitmap, 0, 0);
          setMessage("");
        } finally {
          bitmap.close();
        }
      } catch {
        if (!controller.signal.aborted) setMessage("Preview unavailable");
      } finally {
        pending = undefined;
      }
    }

    function pause() {
      window.clearInterval(timer);
      pending?.abort();
    }
    function visibility() {
      pause();
      if (!document.hidden) {
        void refresh();
        timer = window.setInterval(refresh, 200);
      }
    }
    visibility();
    document.addEventListener("visibilitychange", visibility);
    return () => {
      pause();
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [camera.id]);

  return (
    <article className="panel overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-4 py-3">
        <strong>{camera.name}</strong>
        <span className="badge Online">Online</span>
      </div>
      <div className="relative grid aspect-video place-items-center bg-slate-100 text-slate-500">
        {message && <span>{message}</span>}
        <canvas ref={canvas} hidden={!!message} aria-label={camera.name}
          className="absolute inset-0 w-full h-full object-contain bg-slate-950" />
      </div>
    </article>
  );
}

export default function LivePreview({ cameras }: { cameras: Camera[] }) {
  const online = cameras.filter((camera) => camera.status === "Online");
  return (
    <section className="mb-10">
      <h2 className="mb-5">Live Preview</h2>
      {online.length ? (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {online.map((camera) => <Preview key={camera.id} camera={camera} />)}
        </div>
      ) : (
        <div className="panel empty">No cameras online.</div>
      )}
    </section>
  );
}
