import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Clock,
  LayoutDashboard,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { fetchBenchmarkLatest, fetchHealth, fetchQuarantine } from "./api";
import { BenchmarkView } from "./components/BenchmarkView";
import { OverviewView } from "./components/OverviewView";
import { QuarantineView } from "./components/QuarantineView";
import { StudioView } from "./components/StudioView";
import type { BenchmarkLatestResponse, HealthResponse, NavTab } from "./types";

const FALLBACK_BANNER =
  "Research & Operational-Support Tooling Only. MedDeID-VN is not a diagnostic medical device and is not a certified legal compliance solution. Legal review under Nghị định 13/2023/NĐ-CP is required before use with real patient data.";

const NAV_ITEMS: Array<{ id: NavTab; label: string; sub: string; icon: typeof LayoutDashboard }> = [
  { id: "overview", label: "Overview", sub: "Pipeline & KPIs", icon: LayoutDashboard },
  { id: "studio", label: "De-ID Studio", sub: "Upload & Pixel Diff", icon: ScanLine },
  { id: "benchmark", label: "Benchmarks", sub: "95% CI & Ablations", icon: BarChart3 },
  { id: "quarantine", label: "Quarantine", sub: "Fail-Closed Queue", icon: ShieldAlert },
];

export default function App() {
  const [tab, setTab] = useState<NavTab>("overview");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [quarantineCount, setQuarantineCount] = useState(0);
  const [benchmark, setBenchmark] = useState<BenchmarkLatestResponse | null>(null);

  const refreshMeta = useCallback(async () => {
    try {
      const [h, q, b] = await Promise.all([
        fetchHealth(),
        fetchQuarantine(),
        fetchBenchmarkLatest(),
      ]);
      setHealth(h);
      setQuarantineCount(q.items.length);
      setBenchmark(b);
      setApiError(null);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "API unreachable");
    }
  }, []);

  useEffect(() => {
    void refreshMeta();
    const timer = window.setInterval(() => void refreshMeta(), 20_000);
    return () => window.clearInterval(timer);
  }, [refreshMeta]);

  const banner = health?.banner ?? FALLBACK_BANNER;
  const ttlMin = Math.round((health?.ttl_seconds ?? 900) / 60);

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 flex flex-col">
      {/* Mandatory Safety & Legal Disclaimer Banner */}
      <div className="border-b border-amber-500/25 bg-amber-950/35 px-4 py-2 text-xs text-amber-100/90 flex items-center gap-2.5">
        <ShieldAlert className="h-4 w-4 shrink-0 text-amber-400" />
        <p className="leading-snug">{banner}</p>
      </div>

      <div className="flex flex-1 min-h-0">
        {/* Sidebar Navigation */}
        <aside className="w-64 shrink-0 border-r border-slate-800/80 bg-[#0b1120] flex flex-col">
          <div className="p-5 border-b border-slate-800/80">
            <div className="flex items-center gap-2.5">
              <div className="h-9 w-9 rounded-lg bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center">
                <ShieldCheck className="h-5 w-5 text-cyan-400" />
              </div>
              <div>
                <h1 className="text-sm font-semibold tracking-tight text-white">MedDeID-VN</h1>
                <p className="text-[11px] text-slate-400 font-mono-tech">
                  {health?.profile_version ?? "vn_strict_v1@1.0.0"}
                </p>
              </div>
            </div>
          </div>

          <nav className="p-3 space-y-1 flex-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id)}
                  className={`w-full flex items-center justify-between gap-3 rounded-lg px-3 py-2.5 text-left transition ${
                    active
                      ? "bg-cyan-500/12 text-cyan-100 border border-cyan-500/30"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50 border border-transparent"
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Icon className={`h-4 w-4 shrink-0 ${active ? "text-cyan-400" : ""}`} />
                    <div className="truncate">
                      <div className="text-xs font-medium">{item.label}</div>
                      <div className="text-[10px] text-slate-500">{item.sub}</div>
                    </div>
                  </div>
                  {item.id === "quarantine" && quarantineCount > 0 && (
                    <span className="rounded-full bg-amber-500/20 border border-amber-500/40 px-2 py-0.5 text-[10px] font-mono-tech text-amber-300">
                      {quarantineCount}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Runtime Status Footer */}
          <div className="p-4 border-t border-slate-800/80 space-y-2 text-[11px]">
            <div className="flex items-center justify-between text-slate-400">
              <span className="flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5" />
                API Status
              </span>
              {health && !apiError ? (
                <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                  Online
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-amber-400 font-medium">
                  <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
                  Offline
                </span>
              )}
            </div>
            <div className="flex items-center justify-between text-slate-400">
              <span className="flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5" />
                In-Memory TTL
              </span>
              <span className="font-mono-tech text-slate-200">{ttlMin}m auto-delete</span>
            </div>
            <div className="text-[10px] text-slate-500 pt-1">
              Synthetic / redistributable 2D DICOM only. Zero real patient PHI.
            </div>
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="flex-1 min-w-0 overflow-y-auto">
          <div className="max-w-7xl mx-auto p-6 lg:p-8 space-y-6">
            {apiError && (
              <div className="rounded-lg border border-amber-500/30 bg-amber-950/30 px-4 py-3 text-xs text-amber-200 flex items-center justify-between gap-4">
                <span>
                  Backend API unreachable ({apiError}). Start FastAPI on{" "}
                  <code className="font-mono-tech text-amber-100">127.0.0.1:8000</code> to enable
                  live uploads and quarantine actions.
                </span>
                <button
                  type="button"
                  onClick={() => void refreshMeta()}
                  className="shrink-0 rounded border border-amber-400/40 px-2.5 py-1 text-[11px] hover:bg-amber-500/20"
                >
                  Retry
                </button>
              </div>
            )}

            {tab === "overview" && (
              <OverviewView benchmark={benchmark} onOpenStudio={() => setTab("studio")} />
            )}
            {tab === "studio" && <StudioView onCaseProcessed={() => void refreshMeta()} />}
            {tab === "benchmark" && <BenchmarkView benchmark={benchmark} />}
            {tab === "quarantine" && (
              <QuarantineView onQueueChanged={() => void refreshMeta()} />
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
