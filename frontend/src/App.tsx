import { useCallback, useEffect, useState } from "react";
import { Film, Lock } from "lucide-react";
import { api } from "./api";
import { Dashboard } from "./components/Dashboard";
import { Header } from "./components/Header";
import { SettingsModal } from "./components/SettingsModal";
import { EditorShell } from "./components/editor/EditorShell";
import type { DoctorInfo, JobSummary, Project } from "./types";

function getProjectIdFromUrl(): string | null {
  try {
    const params = new URLSearchParams(window.location.search);
    const id = params.get("project");
    return id && id.trim() ? id.trim() : null;
  } catch {
    return null;
  }
}

export default function App() {
  const [authChecked, setAuthChecked] = useState(false);
  const [authEnabled, setAuthEnabled] = useState(false);
  const [authenticated, setAuthenticated] = useState(true);
  const [password, setPassword] = useState("");
  const [authErr, setAuthErr] = useState("");

  const [doctor, setDoctor] = useState<DoctorInfo | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [discoverable, setDiscoverable] = useState<Array<{ folder: string; source_file: string; host_path: string }>>([]);
  const [activeJobs, setActiveJobs] = useState<JobSummary[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(() => getProjectIdFromUrl());
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [toast, setToast] = useState<{ msg: string; kind: "ok" | "err" } | null>(null);

  const openProject = useCallback((id: string, initialTool?: string) => {
    setSelectedProjectId(id);
    const params = new URLSearchParams();
    params.set("project", id);
    if (initialTool) params.set("tool", initialTool);
    const url = `/editor?${params.toString()}`;
    if (window.location.pathname + window.location.search !== url) {
      window.history.pushState({ projectId: id, tool: initialTool }, "", url);
    }
  }, []);

  const closeProject = useCallback(() => {
    setSelectedProjectId(null);
    if (window.location.pathname !== "/" || window.location.search) {
      window.history.pushState({}, "", "/");
    }
  }, []);

  useEffect(() => {
    const onPop = () => {
      setSelectedProjectId(getProjectIdFromUrl());
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const notify = useCallback((msg: string, kind: "ok" | "err" = "ok") => {
    setToast({ msg, kind });
    setTimeout(() => setToast((cur) => (cur?.msg === msg ? null : cur)), 4500);
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const [projRes, jobRes] = await Promise.all([api.listProjects(), api.listJobs()]);
      setProjects(projRes.projects);
      setDiscoverable(projRes.discoverable_folders || []);
      setActiveJobs(jobRes.jobs || []);
    } catch {
      // handled by auth or toast
    }
  }, []);

  const loadDoctor = useCallback(async () => {
    try {
      const doc = await api.doctor();
      setDoctor(doc);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    api
      .authStatus()
      .then((st) => {
        setAuthEnabled(st.auth_enabled);
        setAuthenticated(st.authenticated);
        setAuthChecked(true);
        if (st.authenticated) {
          loadDoctor();
          loadAll();
        }
      })
      .catch(() => setAuthChecked(true));
  }, [loadAll, loadDoctor]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthErr("");
    try {
      await api.login(password);
      setAuthenticated(true);
      setPassword("");
      loadDoctor();
      loadAll();
    } catch (err: any) {
      setAuthErr(err.message || "Invalid password");
    }
  };

  const handleLogout = async () => {
    await api.logout();
    setAuthenticated(false);
    closeProject();
  };

  if (!authChecked) {
    return <div className="flex h-dvh items-center justify-center bg-[#0A0A0B] text-sm text-zinc-400">Starting AgentCut...</div>;
  }

  if (authEnabled && !authenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0B0E14] p-4">
        <form onSubmit={handleLogin} className="w-full max-w-sm space-y-4 rounded-2xl border border-slate-800 bg-[#131822] p-6 shadow-2xl">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600">
              <Film className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="text-base font-bold text-white">AgentCut Studio</h1>
              <p className="text-xs text-slate-400">Protected Studio Workspace</p>
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Studio Password</label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password..."
                className="w-full rounded-lg border border-slate-700 bg-[#0B0E14] py-2 pl-9 pr-3 text-sm text-white"
              />
            </div>
            {authErr && <p className="mt-1 text-xs text-red-400">{authErr}</p>}
          </div>
          <button type="submit" className="w-full rounded-lg bg-indigo-600 py-2 text-sm font-semibold text-white hover:bg-indigo-500">
            Unlock Studio
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0A0A0B] text-zinc-100">
      {selectedProjectId ? (
        <EditorShell
          projectId={selectedProjectId}
          doctor={doctor}
          onBack={() => {
            closeProject();
            loadAll();
          }}
          onOpenSettings={() => setSettingsOpen(true)}
          onNotify={notify}
        />
      ) : (
        <>
          <Header
            doctor={doctor}
            activeJobs={activeJobs}
            authEnabled={authEnabled}
            onGoHome={() => {
              closeProject();
              loadAll();
            }}
            onOpenSettings={() => setSettingsOpen(true)}
            onLogout={handleLogout}
          />
          <Dashboard
            projects={projects}
            discoverable={discoverable}
            onSelectProject={openProject}
            onRefresh={loadAll}
            onNotify={notify}
          />
        </>
      )}

      <SettingsModal
        open={settingsOpen}
        doctor={doctor}
        onClose={() => setSettingsOpen(false)}
        onRefreshDoctor={loadDoctor}
        onNotify={notify}
      />

      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 max-w-md rounded-xl border px-4 py-3 text-xs font-medium shadow-2xl ${
            toast.kind === "ok"
              ? "border-emerald-500/40 bg-[#10241D] text-emerald-200"
              : "border-red-500/40 bg-[#261216] text-red-200"
          }`}
        >
          {toast.msg}
        </div>
      )}
    </div>
  );
}
