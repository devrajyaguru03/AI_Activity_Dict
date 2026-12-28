import LivePreview from "./components/LivePreview";
import { useWebcam } from "./useWebcam";
import AuthForm from "./components/AuthForm";
import { useState, useEffect } from "react";
import { usePoll } from "./usePoll";
import { ScanLine, Plus, Cpu } from "lucide-react";
import { api, type User, type Camera } from "./api";
import CameraList from "./components/CameraList";
import CameraForm from "./components/CameraForm";
import AlertGrid from "./components/AlertGrid";

const tabId = crypto.randomUUID();
export default function App() {
  const [user, setUser] = useState<User | null>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const clear = () => setUser(null);
    const reload = (event: PageTransitionEvent) => {
      if (event.persisted) location.reload();
    };
    const channel = new BroadcastChannel("dashboard-auth");
    channel.onmessage = (event) => {
      if (event.data !== tabId) clear();
    };
    window.addEventListener("signed-out", clear);
    window.addEventListener("pageshow", reload);
    api<User>("/auth/me", "GET", undefined, controller.signal)
      .then(setUser)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => {
      controller.abort();
      channel.close();
      window.removeEventListener("signed-out", clear);
      window.removeEventListener("pageshow", reload);
    };
  }, []);
  function change(next: User | null) {
    const channel = new BroadcastChannel("dashboard-auth");
    channel.postMessage(tabId);
    channel.close();
    setUser(next);
  }
  if (user === undefined)
    return (
      <div className="grid place-items-center min-h-screen">
        {error ? (
          <button onClick={() => location.reload()}>
            Cannot reach backend. Retry
          </button>
        ) : (
          "Checking session…"
        )}
      </div>
    );
  if (!user) return <AuthForm onSuccess={change} />;
  return <Dashboard key={user.id} user={user} logout={() => change(null)} />;
}

function Dashboard({ user, logout }: { user: User; logout: () => void }) {
  const [leaving, setLeaving] = useState(false);
  async function signOut() {
    setLeaving(true);
    try {
      const id = webcam.id();
      webcam.stop();
      if (id) await api("/cameras/" + id + "/stop", "POST").catch(() => {});
      await api("/auth/logout", "POST");
      logout();
    } catch {
      alert("Logout failed. Check the backend and retry.");
      setLeaving(false);
    }
  }
  const health = usePoll<{ model_ready: boolean; live_preview: boolean }>("/health", 5000);
  const cameras = usePoll<Camera[]>("/cameras", 5000);
  const webcam = useWebcam(cameras.refresh);
  const [editing, edit] = useState<Camera | null>();
  const ready = !!health.data?.model_ready && !health.error;
  return (
    <>
      <header className="bg-white border-b border-slate-200">
        <div className="wrap flex flex-wrap items-center justify-between gap-3 py-5">
          <h1 className="flex items-center gap-3 font-bold tracking-tight text-xl">
            <span className="bg-blue-600 text-white rounded-xl p-2">
              <ScanLine />
            </span>
            AI Activity Detection
          </h1>
          <div className="flex flex-wrap items-center gap-3">
            <span className={"badge " + (ready ? "Online" : "")}>
              <Cpu size={16} />
              {health.error
                ? "Backend Offline"
                : !health.data
                  ? "Checking model"
                  : ready
                    ? "Model Ready"
                    : "Model Not Loaded"}
            </span>
            <strong className="break-all">Hi, {user.company_name}!</strong>
            <button disabled={leaving} onClick={signOut}>
              Logout
            </button>
          </div>
        </div>
      </header>
      <main className="wrap py-10">
        {health.data?.live_preview && cameras.data && !cameras.error && (
          <LivePreview cameras={cameras.data} />
        )}
        <div className="flex items-center justify-between gap-2 mb-5">
          <h2>Camera Management</h2>
          <button className="primary" onClick={() => edit(null)}>
            <Plus />
            Add Camera
          </button>
        </div>
        {cameras.error && <p role="alert">{cameras.error}</p>}
        {cameras.data ? (
          <CameraList
            webcam={webcam}
            rows={cameras.data}
            ready={ready}
            edit={edit}
            refresh={cameras.refresh}
          />
        ) : (
          !cameras.error && "Loading cameras…"
        )}
        <AlertGrid />
      </main>
      {editing !== undefined && (
        <CameraForm
          camera={editing}
          close={() => edit(undefined)}
          refresh={cameras.refresh}
        />
      )}
    </>
  );
}
