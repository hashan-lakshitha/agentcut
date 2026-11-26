import { useState } from "react";
import { api } from "../../api";
import { useEditorState } from "../../hooks/useEditorState";
import type { DoctorInfo } from "../../types";
import { EditorHeader } from "./EditorHeader";
import { ExportModal } from "./ExportModal";
import { IconRail, type EditorToolTab } from "./IconRail";
import { PreviewCanvas } from "./PreviewCanvas";
import { PropertiesPanel } from "./PropertiesPanel";
import { TimelineDock } from "./TimelineDock";
import { AdjustPanel } from "./panels/AdjustPanel";
import { CaptionsPanel } from "./panels/CaptionsPanel";
import { EnhancePanel } from "./panels/EnhancePanel";
import { HighlightsPanel } from "./panels/HighlightsPanel";
import { MediaPanel } from "./panels/MediaPanel";
import { MotionPanel } from "./panels/MotionPanel";
import { NotesVersionsPanel } from "./panels/NotesVersionsPanel";
import { TextCutPanel } from "./panels/TextCutPanel";

interface Props {
  projectId: string;
  doctor: DoctorInfo | null;
  onBack: () => void;
  onOpenSettings: () => void;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

const VALID_TOOLS: EditorToolTab[] = ["media", "motion", "textcut", "highlights", "captions", "enhance", "adjust", "notes"];

function getToolFromUrl(): EditorToolTab {
  try {
    const t = new URLSearchParams(window.location.search).get("tool") as EditorToolTab | null;
    return t && VALID_TOOLS.includes(t) ? t : "media";
  } catch {
    return "media";
  }
}

export function EditorShell({ projectId, doctor, onBack, onOpenSettings, onNotify }: Props) {
  const [activeTool, setActiveToolState] = useState<EditorToolTab>(() => getToolFromUrl());
  const [exportOpen, setExportOpen] = useState(false);
  const st = useEditorState(projectId, onNotify);

  const setActiveTool = (tool: EditorToolTab) => {
    setActiveToolState(tool);
    try {
      const params = new URLSearchParams(window.location.search);
      params.set("project", projectId);
      params.set("tool", tool);
      window.history.replaceState({ projectId, tool }, "", `/editor?${params.toString()}`);
    } catch {
      // ignore history errors
    }
  };

  if (!st.data) {
    return (
      <div className="flex h-dvh w-full flex-col items-center justify-center gap-3 bg-[#0A0A0B] p-6 text-xs text-zinc-400">
        {st.loadError ? (
          <>
            <p className="text-sm font-medium text-red-400">Could not load project: {st.loadError}</p>
            <div className="flex items-center gap-2">
              <button
                onClick={st.load}
                className="rounded-lg bg-[#2EA8FF] px-3 py-1.5 font-semibold text-[#05080D] hover:bg-[#52B8FF]"
              >
                Retry
              </button>
              <button
                onClick={onBack}
                className="rounded-lg border border-white/10 bg-[#141416] px-3 py-1.5 text-zinc-200 hover:bg-white/5"
              >
                Back to Projects
              </button>
            </div>
          </>
        ) : (
          <span>Loading editor workspace...</span>
        )}
      </div>
    );
  }

  const { project, files, highlights, jobs } = st.data;
  const openNotesCount = (st.data.notes || []).filter((n) => n.status === "open").length;
  const enabledOverlaysCount = st.localOverlays.filter((o) => o.enabled !== false).length;

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-[#0A0A0B] text-zinc-100">
      <EditorHeader
        project={project}
        videoFiles={st.videoFiles}
        activeVideoRel={st.activeVideoRel}
        onChangeActiveVideo={st.setActiveVideoRel}
        doctor={doctor}
        jobs={jobs}
        hasRunning={st.hasRunning}
        onBack={onBack}
        onRefresh={st.load}
        onOpenExport={() => setExportOpen(true)}
        onOpenSettings={onOpenSettings}
      />

      <div className="flex min-h-0 flex-1 flex-col gap-1.5 px-1.5 pb-1.5">
        {/* Top Row: Left Tool Rail + Panel | Center Preview Canvas | Right Properties Inspector */}
        <div className="flex min-h-0 flex-[60] gap-1.5 overflow-hidden">
          <aside className="flex w-[330px] shrink-0 overflow-hidden rounded-xl border border-white/[0.08] bg-[#141416] xl:w-[360px]">
            <IconRail
              active={activeTool}
              onChange={setActiveTool}
              openNotesCount={openNotesCount}
              overlaysCount={st.localOverlays.length}
            />
            <div className="min-w-0 flex-1 overflow-hidden">
              {activeTool === "media" && (
                <MediaPanel
                  projectId={projectId}
                  files={files}
                  jobs={jobs}
                  activeVideoRel={st.activeVideoRel}
                  onSelectVideo={st.setActiveVideoRel}
                  onRefresh={st.load}
                  onNotify={onNotify}
                />
              )}
              {activeTool === "motion" && (
                <MotionPanel
                  projectId={projectId}
                  currentTime={st.curTime}
                  brandkit={st.data.brandkit}
                  onOverlayCreated={(oid) => {
                    st.setSelectedOverlayId(oid);
                    st.setSelectedCaptionIdx(null);
                  }}
                  onRefresh={st.load}
                  onNotify={onNotify}
                />
              )}
              {activeTool === "textcut" && (
                <TextCutPanel
                  projectId={projectId}
                  activeVideoRel={st.activeVideoRel}
                  transcriptDoc={st.data.transcript_doc}
                  initialDeletedIds={st.data.manifest?.textcut?.deleted_word_ids}
                  initialTrimPauses={st.data.manifest?.textcut?.trim_pauses_over_s}
                  onSeek={st.seekTo}
                  onRefresh={st.load}
                  onNotify={onNotify}
                />
              )}
              {activeTool === "highlights" && (
                <HighlightsPanel
                  projectId={projectId}
                  activeVideoRel={st.activeVideoRel}
                  highlights={highlights}
                  onSeek={st.seekTo}
                  onRefresh={st.load}
                  onNotify={onNotify}
                />
              )}
              {activeTool === "captions" && (
                <CaptionsPanel
                  projectId={projectId}
                  width={project.width || 1920}
                  height={project.height || 1080}
                  events={st.events}
                  hasTranscript={Boolean(st.data.transcript?.segments?.length)}
                  proofUrl={st.proofUrl}
                  onChangeEvents={st.updateCaptions}
                  onLoadTranscript={() => {
                    const segs = st.data?.transcript?.segments || [];
                    st.updateCaptions(
                      segs.map((s) => ({
                        start: Number(s.start.toFixed(2)),
                        end: Number(s.end.toFixed(2)),
                        style: "Main",
                        text: s.text.trim(),
                        words: s.words,
                      }))
                    );
                    onNotify(`Loaded ${segs.length} caption cues from transcript.`, "ok");
                  }}
                  onSelectCaption={(idx) => {
                    st.setSelectedCaptionIdx(idx);
                    st.setSelectedOverlayId(null);
                  }}
                  onSeek={st.seekTo}
                  onBuilt={(assRel, pUrl) => {
                    st.setAssRelPath(assRel);
                    if (pUrl) st.setProofUrl(pUrl);
                  }}
                  onNotify={onNotify}
                />
              )}
              {activeTool === "enhance" && (
                <EnhancePanel
                  projectId={projectId}
                  activeVideoRel={st.activeVideoRel}
                  onRefresh={st.load}
                  onNotify={onNotify}
                />
              )}
              {activeTool === "adjust" && (
                <AdjustPanel
                  projectId={projectId}
                  grade={st.colorGrade}
                  onChangeGrade={st.setColorGrade}
                  onSaveGrade={async (next) => {
                    await api.updateManifest(projectId, { color_grade: next });
                    await st.load();
                  }}
                  onNotify={onNotify}
                />
              )}
              {activeTool === "notes" && (
                <NotesVersionsPanel
                  projectId={projectId}
                  notes={st.data.notes || []}
                  versions={st.data.versions || []}
                  activeVersion={st.data.manifest?.active_version}
                  onSeek={st.seekTo}
                  onRefresh={st.load}
                  onNotify={onNotify}
                />
              )}
            </div>
          </aside>

          <PreviewCanvas
            projectId={projectId}
            videoRef={st.videoRef}
            iframeRef={st.iframeRef}
            activeVideoFile={st.activeVideoFile}
            width={project.width || 1920}
            height={project.height || 1080}
            fps={project.fps || 30}
            currentTime={st.curTime}
            durationS={st.vidDur}
            playing={st.playing}
            activeOverlay={st.activeOverlay}
            activeElements={st.activeElements}
            localTweaks={st.localTweaks}
            brandkit={st.data.brandkit}
            captions={st.events}
            notes={st.data.notes || []}
            colorGrade={st.colorGrade}
            selectedElId={st.selectedElId}
            selectedCaptionIdx={st.selectedCaptionIdx}
            noteMode={st.noteMode}
            onTogglePlay={st.togglePlay}
            onSeek={st.seekTo}
            onTimeUpdate={st.setCurTime}
            onLoadedDuration={st.setVidDur}
            onPlayingChange={st.setPlaying}
            onIframeLoad={() => st.pushSeekToIframe(st.curTime, st.localTweaks)}
            onSelectEl={st.setSelectedElId}
            onSelectCaption={st.setSelectedCaptionIdx}
            onApplyElementTweak={st.applyElementTweak}
            onToggleNoteMode={(next) => {
              const target = next !== undefined ? next : !st.noteMode;
              st.setNoteMode(target);
              if (target && st.videoRef.current) {
                st.videoRef.current.pause();
                st.setPlaying(false);
              }
            }}
            onCreateFrameNote={async (timestampS, note, bbox) => {
              await api.addNote(projectId, {
                timestamp_s: timestampS,
                note,
                bbox,
                target_file: st.activeVideoRel || undefined,
              });
              onNotify(`Pinned visual frame note at ${timestampS.toFixed(2)}s!`, "ok");
              await st.load();
            }}
          />

          <div className="w-[290px] shrink-0 xl:w-[320px]">
            <PropertiesPanel
              activeOverlay={st.activeOverlay}
              activeElements={st.activeElements}
              selectedElId={st.selectedElId}
              localTweaks={st.localTweaks}
              captions={st.events}
              selectedCaptionIdx={st.selectedCaptionIdx}
              busy={st.busy}
              onSelectEl={st.setSelectedElId}
              onApplyElementTweak={st.applyElementTweak}
              onProofOverlay={async (ov) => {
                st.setBusy("proof");
                try {
                  const localT = Math.max(0.2, Math.min(ov.duration_s, st.curTime - ov.start_s));
                  const r = await api.proofOverlay(projectId, ov.id, localT);
                  window.open(r.proof_url, "_blank");
                  onNotify("Rendered transparent Chromium proof PNG!", "ok");
                } catch (e: any) {
                  onNotify(e.message, "err");
                } finally {
                  st.setBusy(null);
                }
              }}
              onBakeOverlay={async (ov) => {
                st.setBusy("bake");
                try {
                  const isFaceless = !st.activeVideoFile;
                  await api.renderOverlay(projectId, ov.id, {
                    target_file: st.activeVideoRel || undefined,
                    full_canvas_mp4: isFaceless,
                  });
                  onNotify(
                    isFaceless
                      ? `Rendering Full-Canvas MP4 for "${ov.label}" (NVENC job started)!`
                      : `Baking "${ov.label}" onto video (GPU job started)!`,
                    "ok"
                  );
                  await st.load();
                } catch (e: any) {
                  onNotify(e.message, "err");
                } finally {
                  st.setBusy(null);
                }
              }}
              onDeleteOverlay={st.deleteOverlay}
              onChangeCaptions={st.updateCaptions}
            />
          </div>
        </div>

        {/* Bottom Row: Multi-Track Timeline */}
        <div className="min-h-[195px] flex-[40] overflow-hidden">
          <TimelineDock
            projectName={project.name}
            activeVideoName={st.activeVideoFile?.rel_path || "Canvas Backdrop (#0A0E17)"}
            durationS={st.vidDur}
            fps={project.fps || 30}
            currentTime={st.curTime}
            overlays={st.localOverlays}
            captions={st.events}
            notes={st.data.notes || []}
            transcriptDoc={st.data.transcript_doc}
            deletedWordIds={st.data.manifest?.textcut?.deleted_word_ids}
            selectedOverlayId={st.selectedOverlayId}
            selectedCaptionIdx={st.selectedCaptionIdx}
            canUndo={st.canUndo}
            onSeek={st.seekTo}
            onUndo={st.handleUndo}
            onSelectOverlay={(id) => {
              st.setSelectedOverlayId(id);
              st.setSelectedElId(null);
              st.setSelectedCaptionIdx(null);
            }}
            onSelectCaption={(idx) => {
              st.setSelectedCaptionIdx(idx);
              st.setSelectedOverlayId(null);
              st.setSelectedElId(null);
            }}
            onUpdateOverlayTiming={st.updateOverlayTiming}
            onDeleteSelectedOverlay={() => {
              if (st.selectedOverlayId) st.deleteOverlay(st.selectedOverlayId);
            }}
            onPinNote={() => {
              st.setNoteMode(true);
              if (st.videoRef.current) {
                st.videoRef.current.pause();
                st.setPlaying(false);
              }
            }}
            onOpenTextCut={() => setActiveTool("textcut")}
          />
        </div>
      </div>

      <ExportModal
        open={exportOpen}
        project={project}
        activeVideoRel={st.activeVideoRel}
        assFiles={st.assFiles}
        defaultAssRel={st.assRelPath}
        enabledOverlaysCount={enabledOverlaysCount}
        colorGrade={st.colorGrade}
        onClose={() => setExportOpen(false)}
        onRefresh={st.load}
        onNotify={onNotify}
      />
    </div>
  );
}
