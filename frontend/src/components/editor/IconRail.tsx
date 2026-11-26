import {
  Flame,
  FolderOpen,
  History,
  Scissors,
  SlidersHorizontal,
  Sparkles,
  Subtitles,
  Type,
} from "lucide-react";

export type EditorToolTab =
  | "media"
  | "motion"
  | "textcut"
  | "highlights"
  | "captions"
  | "enhance"
  | "adjust"
  | "notes";

interface Props {
  active: EditorToolTab;
  onChange: (tab: EditorToolTab) => void;
  openNotesCount?: number;
  overlaysCount?: number;
}

const ITEMS: Array<{ id: EditorToolTab; label: string; icon: any }> = [
  { id: "media", label: "Media & Assets", icon: FolderOpen },
  { id: "motion", label: "Text & Motion", icon: Type },
  { id: "textcut", label: "Cut by Text", icon: Scissors },
  { id: "highlights", label: "AI Highlights", icon: Flame },
  { id: "captions", label: "Captions (FM/UNI)", icon: Subtitles },
  { id: "enhance", label: "Audio & Reframe", icon: Sparkles },
  { id: "adjust", label: "Color & LUTs", icon: SlidersHorizontal },
  { id: "notes", label: "AI Notes & Versions", icon: History },
];

export function IconRail({ active, onChange, openNotesCount = 0, overlaysCount = 0 }: Props) {
  return (
    <nav
      aria-label="Editor tools"
      className="flex w-11 shrink-0 flex-col items-center gap-1 border-r border-white/[0.07] bg-[#111113] py-2 select-none"
    >
      {ITEMS.map((item) => {
        const Icon = item.icon;
        const isActive = active === item.id;
        const badge =
          item.id === "notes" && openNotesCount > 0
            ? openNotesCount
            : item.id === "motion" && overlaysCount > 0
            ? overlaysCount
            : 0;

        return (
          <button
            key={item.id}
            onClick={() => onChange(item.id)}
            title={item.label}
            className={`relative flex h-9 w-9 items-center justify-center rounded-lg transition ${
              isActive
                ? "bg-[#2EA8FF]/15 text-[#2EA8FF]"
                : "text-zinc-500 hover:bg-white/[0.05] hover:text-zinc-200"
            }`}
          >
            {isActive && <span className="absolute left-0 top-2 bottom-2 w-0.5 rounded-r bg-[#2EA8FF]" />}
            <Icon className="h-4 w-4" />
            {badge > 0 && (
              <span className="absolute top-1 right-1 flex h-3.5 min-w-3.5 items-center justify-center rounded-full bg-[#2EA8FF] px-1 text-[8px] font-bold text-black">
                {badge}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );
}
