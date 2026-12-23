import { useEffect, useRef } from "react";
import { api, type Camera } from "./api";

export async function openWebcam(device: string) {
  if (!navigator.mediaDevices)
    throw Error("Open the dashboard on localhost and allow camera access.");
  try {
    return await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        width: { ideal: 960 },
        height: { ideal: 540 },
        deviceId: device === "default" ? undefined : { exact: device },
      },
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "NotAllowedError")
      throw Error("Allow camera access in your browser and system settings.");
    throw Error(
      "Cannot open this webcam. Check connected cameras and select the device again.",
    );
  }
}

export function release(stream: MediaStream) {
  stream.getTracks().forEach((track) => track.stop());
}

export function useWebcam(refresh: () => void) {
  const active = useRef<
    { id: number; stream: MediaStream; controller: AbortController } | undefined
  >(undefined);
  const mounted = useRef(true);
  function stop() {
    const current = active.current;
    if (!current) return;
    active.current = undefined;
    current.controller.abort();
    release(current.stream);
  }
  useEffect(() => {
    mounted.current = true;
    window.addEventListener("pagehide", stop);
    return () => {
      mounted.current = false;
      window.removeEventListener("pagehide", stop);
      stop();
    };
  }, []);

  async function start(c: Camera) {
    if (active.current) throw Error("Stop your active webcam first.");
    const stream = await openWebcam(c.source);
    if (!mounted.current) {
      release(stream);
      return;
    }
    const controller = new AbortController();
    const signal = controller.signal;
    active.current = { id: c.id, stream, controller };
    const url = "/cameras/" + c.id;
    const video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    video.srcObject = stream;
    let started = false;
    async function failed(error: unknown) {
      if (signal.aborted) return;
      stop();
      if (started) await api(url + "/stop", "POST").catch(() => {});
      if (mounted.current) {
        refresh();
        alert(String(error));
      }
    }
    try {
      await video.play();
      if (signal.aborted) return;
      await api(url + "/start", "POST", undefined, signal);
      started = true;
      const canvas = document.createElement("canvas");
      const scale = Math.min(
        1,
        960 / Math.max(video.videoWidth, video.videoHeight),
      );
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      const ctx = canvas.getContext("2d")!;
      stream.getVideoTracks()[0].onended = () => failed("Webcam disconnected.");
      let previous = -1;
      async function send() {
        if (signal.aborted) return;
        const begin = performance.now();
        try {
          if (video.readyState >= 2 && previous !== video.currentTime) {
            previous = video.currentTime;
            ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
            const jpeg = await new Promise<Blob | null>((resolve) =>
              canvas.toBlob(resolve, "image/jpeg", 0.85),
            );
            if (!jpeg) throw Error("Could not capture frame.");
            await api(url + "/frame", "POST", jpeg, signal);
          }
          if (!signal.aborted)
            window.setTimeout(
              send,
              Math.max(0, 200 - (performance.now() - begin)),
            );
        } catch (error) {
          await failed(error);
        }
      }
      await send();
    } catch (error) {
      await failed(error);
    }
  }
  return { start, stop, id: () => active.current?.id };
}
