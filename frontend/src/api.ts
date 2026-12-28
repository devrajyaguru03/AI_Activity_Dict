export const base = "http://localhost:8000/api";
export type Camera = {
  id: number;
  name: string;
  location: string;
  source_type: "usb" | "ip";
  source: string;
  status: string;
  enabled: number;
  diagnostics?: {
    frames: number;
    peaks: Record<string, number>;
    streaks: Record<string, number>;
    thresholds: Record<string, number>;
    required: number;
    error: string;
  };
};
export type Alert = {
  id: number;
  camera_name: string;
  camera_location: string;
  activity: string;
  confidence: number;
  detected_at: string;
};

export async function api<T>(
  path: string,
  method = "GET",
  data?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await request(path, method, data, signal);
  return response.json();
}

export async function request(
  path: string,
  method = "GET",
  data?: unknown,
  signal?: AbortSignal,
) {
  const response = await fetch(base + path, {
    method,
    credentials: "include",
    signal,
    headers:
      data instanceof Blob
        ? {}
        : data
          ? { "Content-Type": "application/json" }
          : {},
    body: data instanceof Blob ? data : JSON.stringify(data),
  });
  if (response.status === 401 && path !== "/auth/login" && !signal?.aborted)
    window.dispatchEvent(new Event("signed-out"));
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => null))?.detail || "Request failed",
    );
  return response;
}
export type User = { id: number; company_name: string; email: string };
