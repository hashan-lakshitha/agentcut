import { Component, StrictMode, type ErrorInfo, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";

class StudioErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("AgentCut UI error:", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex h-dvh w-full flex-col items-center justify-center gap-3 bg-[#0A0A0B] p-6 text-center text-zinc-200">
          <h1 className="text-base font-semibold text-white">Something went wrong in AgentCut UI</h1>
          <p className="max-w-md text-xs text-zinc-400">{this.state.error.message}</p>
          <div className="flex gap-2">
            <button
              onClick={() => window.location.reload()}
              className="rounded-lg bg-[#2EA8FF] px-3 py-1.5 text-xs font-semibold text-[#05080D] hover:bg-[#52B8FF]"
            >
              Reload Studio
            </button>
            <button
              onClick={() => {
                window.location.href = "/";
              }}
              className="rounded-lg border border-white/10 bg-[#141416] px-3 py-1.5 text-xs text-zinc-300 hover:bg-white/5"
            >
              Back to Dashboard
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <StudioErrorBoundary>
      <App />
    </StudioErrorBoundary>
  </StrictMode>
);
