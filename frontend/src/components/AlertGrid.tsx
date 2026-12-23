import { useState } from "react";
import { usePoll } from "../usePoll";
import { ScanSearch, Trash2, X } from "lucide-react";
import { api, base, type Alert } from "../api";
export default function AlertGrid() {
  const [limit, setLimit] = useState(12);
  const [image, setImage] = useState("");
  const { data, error, refresh } = usePoll<{ items: Alert[]; more: boolean }>(
    "/alerts?limit=" + limit,
    2000,
  );
  async function remove(id: number) {
    if (!confirm("Delete this alert and its snapshot permanently?")) return;
    try {
      await api("/alerts/" + id, "DELETE");
      refresh();
    } catch (e) {
      alert(String(e));
    }
  }
  return (
    <section className="mt-10">
      <h2>Detection Alerts</h2>
      <p className="mt-1 mb-5 text-slate-500">
        AI predictions require human review.
      </p>
      {error && <p role="alert">{error}</p>}
      {!data && !error && "Loading alerts…"}
      {data && !data.items.length && (
        <div className="panel empty py-16!">
          <ScanSearch />
          <strong>No alerts yet</strong>Confirmed detections will appear here.
        </div>
      )}
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
        {data?.items.map((a) => {
          const url = base + "/alerts/" + a.id + "/snapshot";
          return (
            <article className="panel overflow-hidden" key={a.id}>
              <button className="snapshot" onClick={() => setImage(url)}>
                <img
                  loading="lazy"
                  className="aspect-video object-contain w-full"
                  src={url}
                  alt={a.activity + " snapshot"}
                />
              </button>
              <div className="p-5 space-y-2">
                <div className="flex justify-between items-center">
                  <strong className="capitalize text-lg">{a.activity}</strong>
                  <span className="badge">
                    Confidence {Math.round(a.confidence * 100)}%
                  </span>
                </div>
                <p>
                  {a.camera_name} · {a.camera_location}
                </p>
                <div className="flex justify-between items-center text-slate-500">
                  <time>{new Date(a.detected_at).toLocaleString()}</time>
                  <button
                    title="Delete alert"
                    className="danger"
                    onClick={() => remove(a.id)}
                  >
                    <Trash2 />
                  </button>
                </div>
              </div>
            </article>
          );
        })}
      </div>
      {data?.more && (
        <button className="mx-auto mt-6" onClick={() => setLimit(limit + 12)}>
          Load More
        </button>
      )}
      {image && (
        <dialog
          className="panel p-2"
          ref={(d) => {
            if (d && !d.open) d.showModal();
          }}
          onCancel={() => setImage("")}
        >
          <button
            title="Close"
            className="ml-auto mb-2"
            onClick={() => setImage("")}
          >
            <X />
          </button>
          <img src={image} className="max-h-[80vh]" alt="Detection snapshot" />
        </dialog>
      )}
    </section>
  );
}
