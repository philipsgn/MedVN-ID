import { useCallback, useEffect, useState } from "react";
import { RotateCw, ScanLine, ShieldAlert, ShieldCheck } from "lucide-react";
import { fetchHealth, fetchQuarantine } from "./api";
import { BrandMark } from "./components/BrandMark";
import { QuarantineView } from "./components/QuarantineView";
import { SnowfallLayer } from "./components/SnowfallLayer";
import { StudioView } from "./components/StudioView";
import type { HealthResponse, NavTab } from "./types";

const PRIMARY_NAV: Array<{ id: NavTab; label: string; icon: typeof ScanLine }> = [
  { id: "studio", label: "Workspace", icon: ScanLine },
  { id: "quarantine", label: "Quarantine", icon: ShieldAlert },
];

export default function App() {
  const [tab, setTab] = useState<NavTab>("studio");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [quarantineCount, setQuarantineCount] = useState(0);

  const refreshMeta = useCallback(async () => {
    try {
      const [h, q] = await Promise.all([fetchHealth(), fetchQuarantine()]);
      setHealth(h);
      setQuarantineCount(q.items.length);
      setApiError(null);
    } catch {
      setApiError("Service temporarily unavailable");
    }
  }, []);

  useEffect(() => {
    void refreshMeta();
    const timer = window.setInterval(() => void refreshMeta(), 20_000);
    return () => window.clearInterval(timer);
  }, [refreshMeta]);

  const ttlMin = Math.round((health?.ttl_seconds ?? 900) / 60);
  const apiOnline = Boolean(health && health.status === "ok" && !apiError);

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-[#141C18] flex flex-col relative">
      <SnowfallLayer enabled />

      {/* Slender Translucent Compliance Hairline */}
      <div
        title={
          health?.banner ??
          "Research & Operational-Support Tooling Only. Legal review under Nghị định 13/2023/NĐ-CP is required before use with real patient data."
        }
        className="w-full bg-[#143D2B]/95 text-[#FAF7F2]/95 px-4 py-1.5 text-[11px] flex items-center justify-center gap-2 tracking-wide"
      >
        <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#E5C170]" strokeWidth={1.6} />
        <p className="text-center">
          Research tooling only · Not a diagnostic device · Not a legal compliance solution · Legal
          review under <span className="text-[#F3DC9E]">Nghị định 13/2023/NĐ-CP</span> required ·
          Synthetic 2D data only
        </p>
      </div>

      {/* Floating Frosted-Glass Pill HUD */}
      <header className="sticky top-3 z-30 px-4 sm:px-6 mt-3">
        <div className="nw-glass max-w-6xl mx-auto rounded-full px-2.5 sm:px-3.5 py-1.5 grid grid-cols-[1fr_auto] md:grid-cols-[1fr_auto_1fr] items-center gap-2">
          {/* Left: Brand */}
          <div className="flex items-center justify-start min-w-0">
            <button
              type="button"
              onClick={() => setTab("studio")}
              className="flex items-center gap-2.5 text-left cursor-pointer fg-press rounded-full pr-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B]"
            >
              <BrandMark className="h-9 w-9" />
              <span className="font-editorial text-lg font-semibold text-[#141C18] tracking-tight truncate">
                MedDeID-VN
              </span>
            </button>
          </div>

          {/* Center: Slender Icon+Word Pill Toggle */}
          <nav
            aria-label="Primary navigation"
            className="col-span-2 md:col-span-1 order-3 md:order-2 flex items-center justify-center gap-1 rounded-full bg-[#143D2B]/[0.05] p-1 justify-self-center w-full md:w-auto"
          >
            {PRIMARY_NAV.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id)}
                  aria-current={active ? "page" : undefined}
                  className={`cursor-pointer fg-press flex-1 md:flex-initial justify-center min-h-[36px] inline-flex items-center gap-1.5 rounded-full px-4 text-xs font-medium ${
                    active
                      ? "bg-[#143D2B] text-[#FAF7F2] shadow-sm"
                      : "text-[#52635B] hover:text-[#141C18] hover:bg-white/70"
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 ${active ? "text-[#E5C170]" : ""}`}
                    strokeWidth={1.6}
                  />
                  <span>{item.label}</span>
                  {item.id === "quarantine" && quarantineCount > 0 && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 text-[10px] font-mono-tech leading-none ${
                        active
                          ? "bg-[#9E1B32] text-[#FAF7F2]"
                          : "bg-[#9E1B32]/15 text-[#9E1B32]"
                      }`}
                    >
                      {quarantineCount}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Right: Compact Live Dot + Auto-Purge */}
          <div className="flex items-center justify-end order-2 md:order-3">
            <div
              title={`Processed items auto-delete after ${ttlMin} minutes.`}
              className="nw-glass-soft rounded-full px-3 min-h-[34px] inline-flex items-center gap-2 text-[11px] font-medium"
            >
              <span
                className={`h-2 w-2 rounded-full ${apiOnline ? "bg-[#1E7A50]" : "bg-[#9E1B32]"}`}
              />
              <span className={apiOnline ? "text-[#143D2B]" : "text-[#9E1B32]"}>
                {apiOnline ? "Online" : "Offline"}
              </span>
              <span className="hidden sm:block h-3 w-px bg-[#143D2B]/15" aria-hidden="true" />
              <span className="hidden sm:inline font-mono-tech text-[#52635B]">{ttlMin}m</span>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-7 space-y-6">
        {apiError && (
          <div className="nw-glass-soft rounded-2xl border border-[#9E1B32]/25 px-4 py-2.5 text-xs text-[#7F1528] flex items-center justify-between gap-3">
            <span className="inline-flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 shrink-0 text-[#9E1B32]" strokeWidth={1.6} />
              <span>Service temporarily unavailable</span>
            </span>
            <button
              type="button"
              onClick={() => void refreshMeta()}
              aria-label="Retry connection"
              className="cursor-pointer fg-press min-h-[32px] min-w-[32px] rounded-full bg-white/80 border border-[#9E1B32]/25 flex items-center justify-center text-[#9E1B32]"
            >
              <RotateCw className="h-3.5 w-3.5" strokeWidth={1.6} />
            </button>
          </div>
        )}

        {tab === "studio" ? (
          <StudioView onCaseProcessed={() => void refreshMeta()} />
        ) : (
          <QuarantineView onQueueChanged={() => void refreshMeta()} />
        )}
      </main>
    </div>
  );
}
