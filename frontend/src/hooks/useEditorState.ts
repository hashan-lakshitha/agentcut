import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import type {
  CaptionEvent,
  ColorGradeConfig,
  OverlayElementInfo,
  OverlayItem,
  ProjectDetailResponse,
} from "../types";

export interface EditorHistorySnapshot {
  overlays: OverlayItem[];
  tweaks: Record<string, Record<string, Record<string, any>>>;
  captions: CaptionEvent[];
}

const DEFAULT_GRADE: ColorGradeConfig = {
  preset: "broadcast_lift",
  lut_name: "",
  lut_intensity: 1.0,
  exposure: 0,
  contrast: 1,
  saturation: 1,
  warmth: 0,
  gamma: 1,
  vignette: 0,
};

function readSessionEditorState(projectId: string): { activeVideoRel?: string; curTime?: number } {
  try {
    const raw = sessionStorage.getItem(`agentcut:editor:${projectId}`);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

export function useEditorState(projectId: string, onNotify: (msg: string, kind?: "ok" | "err") => void) {
  const initialSession = useMemo(() => readSessionEditorState(projectId), [projectId]);
  const [data, setData] = useState<ProjectDetailResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [activeVideoRel, setActiveVideoRel] = useState(initialSession.activeVideoRel || "");

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [curTime, setCurTime] = useState(initialSession.curTime || 0);
  const [vidDur, setVidDur] = useState(10);
  const [noteMode, setNoteMode] = useState(false);

  const [localOverlays, setLocalOverlays] = useState<OverlayItem[]>([]);
  const [localTweaks, setLocalTweaks] = useState<Record<string, Record<string, Record<string, any>>>>({});
  const [events, setEvents] = useState<CaptionEvent[]>([]);
  const [undoStack, setUndoStack] = useState<EditorHistorySnapshot[]>([]);
  const [redoStack, setRedoStack] = useState<EditorHistorySnapshot[]>([]);

  const [elementsByOverlay, setElementsByOverlay] = useState<Record<string, OverlayElementInfo[]>>({});
  const [selectedOverlayId, setSelectedOverlayId] = useState<string | null>(null);
  const [selectedElId, setSelectedElId] = useState<string | null>(null);
  const [selectedCaptionIdx, setSelectedCaptionIdx] = useState<number | null>(null);
  const [assRelPath, setAssRelPath] = useState("");
  const [proofUrl, setProofUrl] = useState<string | null>(null);
  const [colorGrade, setColorGrade] = useState<ColorGradeConfig>(DEFAULT_GRADE);
  const [busy, setBusy] = useState<string | null>(null);

  const activeVideoRelRef = useRef(activeVideoRel);
  activeVideoRelRef.current = activeVideoRel;
  const eventsCountRef = useRef(events.length);
  eventsCountRef.current = events.length;

  useEffect(() => {
    try {
      sessionStorage.setItem(
        `agentcut:editor:${projectId}`,
        JSON.stringify({ activeVideoRel, curTime: Number(curTime.toFixed(2)) })
      );
    } catch {
      // ignore storage quota errors
    }
  }, [projectId, activeVideoRel, curTime]);

  const load = useCallback(async () => {
    try {
      setLoadError(null);
      const res = await api.getProject(projectId);
      setData(res);
      if (res.project.duration_s) setVidDur(res.project.duration_s);
      const curRel = activeVideoRelRef.current;
      const hasCurrent = curRel && res.files.some((f) => f.rel_path === curRel && f.kind === "video");
      if (!hasCurrent) {
        const src = res.files.find((f) => f.rel_path === "source.mp4") || res.files.find((f) => f.kind === "video");
        if (src) {
          setActiveVideoRel(src.rel_path);
        } else if (curTime === 0 && (res.manifest?.overlays?.length || 0) > 0) {
          // Jump straight to 1.2s on faceless motion scenes so animated 3D/kinetic elements are immediately visible
          setCurTime(Math.min(1.2, (res.project.duration_s || 6) * 0.25));
        }
      }
      setLocalOverlays(res.manifest?.overlays || []);
      if (res.tweaks?.overlays) setLocalTweaks(res.tweaks.overlays);
      if (res.manifest?.color_grade) setColorGrade(res.manifest.color_grade);
      if (res.caption_draft && eventsCountRef.current === 0) {
        setEvents(res.caption_draft.events || []);
        if (res.caption_draft.last_ass_path) setAssRelPath(res.caption_draft.last_ass_path);
        if (res.caption_draft.last_proof_path) {
          setProofUrl(`/api/media/${projectId}/${res.caption_draft.last_proof_path}?t=${Date.now()}`);
        }
      }
    } catch (e: any) {
      const msg = e?.message || "Failed to load project.";
      setLoadError(msg);
      onNotify(msg, "err");
    }
  }, [projectId, onNotify]);

  useEffect(() => {
    load();
  }, [load]);

  // Real-time Server-Sent Events (SSE) subscription for running background jobs (replaces blind polling)
  const runningJobIds = useMemo(
    () => (data?.jobs || []).filter((j) => j.status === "running").map((j) => j.job_id),
    [data?.jobs]
  );
  const runningKey = runningJobIds.join(",");

  useEffect(() => {
    if (!runningJobIds.length) return;
    const sources = runningJobIds.map((jid) => {
      const es = new EventSource(`/api/jobs/${jid}/stream`);
      es.onmessage = (ev) => {
        try {
          const st = JSON.parse(ev.data);
          if (st.status && st.status !== "running") {
            es.close();
            load();
          }
        } catch {
          // ignore malformed heartbeat
        }
      };
      es.onerror = () => es.close();
      return es;
    });
    return () => sources.forEach((es) => es.close());
  }, [runningKey]);

  const videoFiles = useMemo(() => (data?.files || []).filter((f) => f.kind === "video"), [data?.files]);
  const assFiles = useMemo(() => (data?.files || []).filter((f) => f.name.endsWith(".ass")), [data?.files]);
  const activeVideoFile = useMemo(
    () => videoFiles.find((f) => f.rel_path === activeVideoRel) || videoFiles[0] || null,
    [videoFiles, activeVideoRel]
  );

  const activeOverlay = useMemo(() => {
    const enabled = localOverlays.filter((o) => o.enabled !== false);
    if (selectedOverlayId) {
      const sel = enabled.find((o) => o.id === selectedOverlayId);
      if (sel) return sel;
    }
    return enabled.find((o) => curTime >= o.start_s && curTime <= o.end_s) || null;
  }, [localOverlays, selectedOverlayId, curTime]);

  const activeElements = activeOverlay ? elementsByOverlay[activeOverlay.id] || [] : [];

  useEffect(() => {
    const onMsg = (ev: MessageEvent) => {
      if (iframeRef.current?.contentWindow && ev.source !== iframeRef.current.contentWindow) return;
      if (ev.data?.type === "va:elements" && ev.data.overlayId) {
        setElementsByOverlay((prev) => ({ ...prev, [ev.data.overlayId]: ev.data.elements || [] }));
      }
    };
    window.addEventListener("message", onMsg);
    return () => window.removeEventListener("message", onMsg);
  }, []);

  const pushSeekToIframe = useCallback(
    (tSec: number, tweaksMap = localTweaks) => {
      if (!activeOverlay || !iframeRef.current?.contentWindow) return;
      const localT = Math.max(0, Math.min(activeOverlay.duration_s, tSec - activeOverlay.start_s));
      iframeRef.current.contentWindow.postMessage(
        {
          type: "va:seek",
          overlayId: activeOverlay.id,
          t: localT,
          tweaks: tweaksMap[activeOverlay.id] || {},
          brandkit: data?.brandkit,
        },
        "*"
      );
    },
    [activeOverlay, localTweaks, data?.brandkit]
  );

  useEffect(() => {
    pushSeekToIframe(curTime, localTweaks);
  }, [curTime, localTweaks, pushSeekToIframe]);

  useEffect(() => {
    if (!playing) return;
    let rafId = 0;
    let lastTs = performance.now();
    let virtualT = curTime;
    const tick = (now: number) => {
      if (videoRef.current) {
        setCurTime(videoRef.current.currentTime);
        pushSeekToIframe(videoRef.current.currentTime);
      } else {
        // Virtual 60fps playhead for Faceless / 3D Motion Scenes (no <video> required!)
        const dt = Math.min(0.1, (now - lastTs) / 1000);
        lastTs = now;
        const maxDur = Math.max(0.5, vidDur || 6);
        virtualT = (virtualT + dt) % maxDur;
        setCurTime(virtualT);
        pushSeekToIframe(virtualT);
      }
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [playing, vidDur, pushSeekToIframe]);

  const seekTo = useCallback(
    (sec: number) => {
      const clamped = Math.max(0, Math.min(vidDur || 10, sec));
      setCurTime(clamped);
      if (videoRef.current) videoRef.current.currentTime = clamped;
    },
    [vidDur]
  );

  const togglePlay = useCallback(() => {
    const v = videoRef.current;
    if (!v) {
      setPlaying((p) => !p);
      return;
    }
    if (v.paused) {
      v.play().catch(() => {});
      setPlaying(true);
    } else {
      v.pause();
      setPlaying(false);
    }
  }, []);

  const pushHistory = useCallback(() => {
    setUndoStack((prev) => [...prev.slice(-29), { overlays: localOverlays, tweaks: localTweaks, captions: events }]);
    setRedoStack([]);
  }, [localOverlays, localTweaks, events]);

  const restoreSnapshot = useCallback(
    (snap: EditorHistorySnapshot) => {
      setLocalOverlays(snap.overlays);
      setLocalTweaks(snap.tweaks);
      setEvents(snap.captions);
      api.updateManifest(projectId, { overlays: snap.overlays }).catch(() => {});
      if (activeOverlay && snap.tweaks[activeOverlay.id]) {
        api.saveTweaks(projectId, activeOverlay.id, snap.tweaks[activeOverlay.id]).catch(() => {});
      }
      pushSeekToIframe(curTime, snap.tweaks);
    },
    [activeOverlay, curTime, projectId, pushSeekToIframe]
  );

  const handleUndo = useCallback(() => {
    if (!undoStack.length) return;
    const target = undoStack[undoStack.length - 1];
    setRedoStack((r) => [...r.slice(-29), { overlays: localOverlays, tweaks: localTweaks, captions: events }]);
    setUndoStack((u) => u.slice(0, -1));
    restoreSnapshot(target);
  }, [undoStack, localOverlays, localTweaks, events, restoreSnapshot]);

  const handleRedo = useCallback(() => {
    if (!redoStack.length) return;
    const target = redoStack[redoStack.length - 1];
    setUndoStack((u) => [...u.slice(-29), { overlays: localOverlays, tweaks: localTweaks, captions: events }]);
    setRedoStack((r) => r.slice(0, -1));
    restoreSnapshot(target);
  }, [redoStack, localOverlays, localTweaks, events, restoreSnapshot]);

  const applyElementTweak = useCallback(
    async (overlayId: string, elId: string, patch: Record<string, any>, commit = true) => {
      if (commit) pushHistory();
      let nextOvMap: Record<string, Record<string, any>> = {};
      setLocalTweaks((prev) => {
        const ovCur = { ...(prev[overlayId] || {}) };
        ovCur[elId] = { ...(ovCur[elId] || {}), ...patch };
        nextOvMap = ovCur;
        const nextAll = { ...prev, [overlayId]: ovCur };
        pushSeekToIframe(curTime, nextAll);
        return nextAll;
      });
      if (commit) {
        try {
          await api.saveTweaks(projectId, overlayId, { [elId]: nextOvMap[elId] });
        } catch (e: any) {
          onNotify(e.message, "err");
        }
      }
    },
    [curTime, projectId, pushHistory, pushSeekToIframe, onNotify]
  );

  const updateOverlayTiming = useCallback(
    async (overlayId: string, startS: number, durS: number, commit: boolean) => {
      if (commit) pushHistory();
      const next = localOverlays.map((o) =>
        o.id === overlayId ? { ...o, start_s: startS, duration_s: durS, end_s: Number((startS + durS).toFixed(2)) } : o
      );
      setLocalOverlays(next);
      if (commit) {
        try {
          await api.updateManifest(projectId, { overlays: next });
        } catch (e: any) {
          onNotify(e.message, "err");
        }
      }
    },
    [localOverlays, projectId, pushHistory, onNotify]
  );

  const updateCaptions = useCallback(
    (next: CaptionEvent[]) => {
      pushHistory();
      setEvents(next);
    },
    [pushHistory]
  );

  const deleteOverlay = useCallback(
    async (ovId: string) => {
      pushHistory();
      await api.deleteOverlay(projectId, ovId);
      if (selectedOverlayId === ovId) {
        setSelectedOverlayId(null);
        setSelectedElId(null);
      }
      onNotify("Overlay removed.", "ok");
      await load();
    },
    [projectId, selectedOverlayId, pushHistory, load, onNotify]
  );

  // Global Shortcuts: Space, Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z, N, Arrow nudging
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement ||
        e.target instanceof HTMLSelectElement
      ) {
        return;
      }
      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {
        e.preventDefault();
        handleUndo();
      } else if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === "y" || (e.shiftKey && e.key.toLowerCase() === "z"))) {
        e.preventDefault();
        handleRedo();
      } else if (e.key.toLowerCase() === "n" && !e.ctrlKey && !e.metaKey) {
        setNoteMode((v) => !v);
        if (videoRef.current) {
          videoRef.current.pause();
          setPlaying(false);
        }
      } else if (selectedElId && activeOverlay && ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key)) {
        e.preventDefault();
        const step = e.shiftKey ? 15 : 3;
        const cur = localTweaks[activeOverlay.id]?.[selectedElId] || {};
        const dx = Number(cur.dx || 0) + (e.key === "ArrowRight" ? step : e.key === "ArrowLeft" ? -step : 0);
        const dy = Number(cur.dy || 0) + (e.key === "ArrowDown" ? step : e.key === "ArrowUp" ? -step : 0);
        applyElementTweak(activeOverlay.id, selectedElId, { dx, dy }, true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [togglePlay, handleUndo, handleRedo, selectedElId, activeOverlay, localTweaks, applyElementTweak]);

  return {
    data,
    loadError,
    load,
    activeVideoRel,
    setActiveVideoRel,
    videoRef,
    iframeRef,
    playing,
    setPlaying,
    curTime,
    setCurTime,
    vidDur,
    setVidDur,
    noteMode,
    setNoteMode,
    localOverlays,
    localTweaks,
    events,
    updateCaptions,
    canUndo: undoStack.length > 0,
    handleUndo,
    activeOverlay,
    activeElements,
    selectedOverlayId,
    setSelectedOverlayId,
    selectedElId,
    setSelectedElId,
    selectedCaptionIdx,
    setSelectedCaptionIdx,
    assRelPath,
    setAssRelPath,
    proofUrl,
    setProofUrl,
    colorGrade,
    setColorGrade,
    busy,
    setBusy,
    videoFiles,
    assFiles,
    activeVideoFile,
    hasRunning: runningJobIds.length > 0,
    pushSeekToIframe,
    seekTo,
    togglePlay,
    applyElementTweak,
    updateOverlayTiming,
    deleteOverlay,
  };
}
