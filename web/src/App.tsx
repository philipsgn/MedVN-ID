import { useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  ClipboardCheck,
  GitBranch,
  ScanLine,
  ShieldAlert,
} from "lucide-react";
import { fetchBenchmarkLatest, fetchHealth, fetchQuarantine } from "./api";
import { BenchmarkView } from "./components/BenchmarkView";
import { BrandMark } from "./components/BrandMark";
import { PipelineModelsView } from "./components/PipelineModelsView";
import { QuarantineView } from "./components/QuarantineView";
import { SnowfallLayer } from "./components/SnowfallLayer";
import { StudioView } from "./components/StudioView";
import type { BenchmarkLatestResponse, EngineeringTab, HealthResponse, NavTab } from "./types";

const FALLBACK_BANNER =
  "Research & Operational-Support Tooling Only. MedDeID-VN is not a diagnostic medical device and is not a certified legal compliance solution. Legal review under Nghị định 13/2023/NĐ-CP is required before use with real patient data.";

const PRIMARY_NAV: Array<{ id: NavTab; label: string; icon: typeof ScanLine }> = [
  { id: "studio", label: "De-ID Workspace", icon: ScanLine },
  { id: "quarantine", label: "Quarantine Desk", icon: ShieldAlert },
];

const ENGINEERING_NAV: Array<{
  id: EngineeringTab;
  label: string;
  path: string;
  icon: typeof GitBranch;
}> = [
  { id: "pipeline", label: "Pipeline & AI Models", path: "/engineering/models", icon: GitBranch },
  {
    id: "verification",
    label: "System Verification",
    path: "/engineering/verification",
    icon: ClipboardCheck,
  },
];

function parseRoute(pathname: string): {
  mode: "platform" | "engineering";
  engTab: EngineeringTab;
} {
  const clean = pathname.replace(/\/+$/, "") || "/";
  if (clean === "/engineering" || clean.startsWith("/engineering/")) {
    return {
      mode: "engineering",
      engTab: clean === "/engineering/verification" ? "verification" : "pipeline",
    };
  }
  return { mode: "platform", engTab: "pipeline" };
}

export default function App() {
  const [route, setRoute] = useState(() => parseRoute(window.location.pathname));
  const [tab, setTab] = useState<NavTab>("studio");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [quarantineCount, setQuarantineCount] = useState(0);
  const [benchmark, setBenchmark] = useState<BenchmarkLatestResponse | null>(null);

  const navigate = useCallback((path: string) => {
    if (window.location.pathname !== path) {
      window.history.pushState({}, "", path);
    }
    setRoute(parseRoute(path));
  }, []);

  useEffect(() => {
    const onPopState = () => setRoute(parseRoute(window.location.pathname));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const refreshMeta = useCallback(async () => {
    try {
      const [h, q] = await Promise.all([fetchHealth(), fetchQuarantine()]);
      setHealth(h);
      setQuarantineCount(q.items.length);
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

  // Fetch benchmark/QA ledger exclusively on the hidden /engineering route.
  useEffect(() => {
    if (route.mode !== "engineering") {
      return;
    }
    let active = true;
    void fetchBenchmarkLatest()
      .then((b) => {
        if (active) {
          setBenchmark(b);
        }
      })
      .catch(() => {
        if (active) {
          setBenchmark(null);
        }
      });
    return () => {
      active = false;
    };
  }, [route.mode]);

  const banner = health?.banner ?? FALLBACK_BANNER;
  const ttlMin = Math.round((health?.ttl_seconds ?? 900) / 60);
  const isEngineering = route.mode === "engineering";
  const apiOnline = Boolean(health && !apiError);

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-[#141C18] nw-paper-bg flex flex-col relative">
      {/* Winter snowfall always enabled (auto-disabled under prefers-reduced-motion) */}
      <SnowfallLayer enabled />

      {/* Deep Pine Compliance Ribbon */}
      <div className="bg-[#143D2B] text-[#FAF7F2] border-b border-[#C89B3C]/35 px-4 py-2 text-xs flex items-center justify-center gap-2.5">
        <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-[#E5C170]" />
        <p className="leading-snug text-center max-w-6xl">{banner}</p>
      </div>

      {/* Balanced 3-Column Nordic Editorial Top HUD */}
      <header className="sticky top-0 z-30 border-b border-[#E2DACB] bg-[#FAF7F2]/92 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3 grid grid-cols-[1fr_auto] lg:grid-cols-[1fr_auto_1fr] items-center gap-3">
          {/* Left: Custom Brand Mark */}
          <div className="flex items-center justify-start min-w-0">
            <button
              type="button"
              onClick={() => {
                navigate("/");
                setTab("studio");
              }}
              className="flex items-center gap-3 text-left cursor-pointer fg-press rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-2 focus-visible:ring-offset-[#FAF7F2] min-h-[44px]"
            >
              <BrandMark className="h-10 w-10" />
              <span className="truncate">
                <span className="block font-editorial text-xl font-semibold leading-none text-[#141C18] tracking-tight">
                  MedDeID-VN
                </span>
                <span className="block text-[11px] font-medium text-[#4A5D54] mt-1">
                  {isEngineering ? "Engineering & QA" : "2D DICOM Privacy"}
                </span>
              </span>
            </button>
          </div>

          {/* Center: Dead-Centered Segmented Navigation Pill */}
          <nav
            aria-label="Primary navigation"
            className="col-span-2 lg:col-span-1 order-3 lg:order-2 flex items-center justify-center gap-1 rounded-2xl bg-[#F2ECE1] border border-[#E2DACB] p-1 shadow-[0_1px_0_rgba(255,255,255,0.75)_inset] justify-self-center w-full sm:w-auto"
          >
            {isEngineering ? (
              <>
                <button
                  type="button"
                  onClick={() => {
                    navigate("/");
                    setTab("studio");
                  }}
                  className="cursor-pointer fg-press min-h-[42px] inline-flex items-center gap-1.5 rounded-xl px-3 text-xs font-bold text-[#4A5D54] hover:text-[#141C18] hover:bg-white/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B]"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  <span>Workspace</span>
                </button>
                {ENGINEERING_NAV.map((item) => {
                  const Icon = item.icon;
                  const active = route.engTab === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => navigate(item.path)}
                      aria-current={active ? "page" : undefined}
                      className={`cursor-pointer fg-press min-h-[42px] inline-flex items-center gap-2 rounded-xl px-3.5 text-xs font-bold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-1 ${
                        active
                          ? "bg-[#143D2B] text-[#FAF7F2] shadow-sm"
                          : "text-[#4A5D54] hover:text-[#141C18] hover:bg-white/75"
                      }`}
                    >
                      <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#E5C170]" : ""}`} />
                      <span className="whitespace-nowrap">{item.label}</span>
                    </button>
                  );
                })}
              </>
            ) : (
              PRIMARY_NAV.map((item) => {
                const Icon = item.icon;
                const active = tab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setTab(item.id)}
                    aria-current={active ? "page" : undefined}
                    className={`cursor-pointer fg-press flex-1 sm:flex-initial justify-center min-h-[42px] inline-flex items-center gap-2 rounded-xl px-4 text-xs font-bold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-1 ${
                      active
                        ? "bg-[#143D2B] text-[#FAF7F2] shadow-sm"
                        : "text-[#4A5D54] hover:text-[#141C18] hover:bg-white/75"
                    }`}
                  >
                    <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#E5C170]" : ""}`} />
                    <span className="whitespace-nowrap">{item.label}</span>
                    {item.id === "quarantine" && quarantineCount > 0 && (
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-mono-tech font-semibold ${
                          active
                            ? "bg-[#9E1B32] text-[#FAF7F2]"
                            : "bg-[#9E1B32]/15 text-[#9E1B32] border border-[#9E1B32]/30"
                        }`}
                      >
                        {quarantineCount}
                      </span>
                    )}
                  </button>
                );
              })
            )}
          </nav>

          {/* Right: Single Unified Status Pill */}
          <div className="flex items-center justify-end order-2 lg:order-3">
            <div
              title={`Uploaded files remain in server memory only and are automatically deleted after ${ttlMin} minutes.`}
              className="inline-flex items-center gap-2.5 rounded-full border border-[#E2DACB] bg-white px-3.5 min-h-[38px] text-[11px] shadow-[0_1px_2px_rgba(20,28,24,0.04)]"
            >
              <span
                className={`inline-flex items-center gap-1.5 font-bold ${
                  apiOnline ? "text-[#143D2B]" : "text-[#9E1B32]"
                }`}
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    apiOnline ? "bg-[#1E7A50]" : "bg-[#9E1B32]"
                  }`}
                />
                {apiOnline ? "API Online" : "API Offline"}
              </span>
              <span className="hidden sm:block h-3.5 w-px bg-[#E2DACB]" aria-hidden="true" />
              <span className="hidden sm:inline font-medium text-[#4A5D54] whitespace-nowrap">
                Auto-purges in {ttlMin}m
              </span>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        {apiError && (
          <div className="rounded-xl border border-[#9E1B32]/30 bg-[#9E1B32]/8 px-4 py-3 text-xs text-[#7F1528] flex flex-wrap items-center justify-between gap-3">
            <span>
              Backend API unreachable ({apiError}). Start local services with{" "}
              <code className="font-mono-tech bg-white/70 px-1.5 py-0.5 rounded">
                .\start_local.bat
              </code>{" "}
              to run live DICOM uploads and quarantine reviews.
            </span>
            <button
              type="button"
              onClick={() => void refreshMeta()}
              className="cursor-pointer fg-press min-h-[36px] rounded-lg border border-[#9E1B32]/40 bg-white px-3 text-[11px] font-bold text-[#9E1B32] hover:bg-[#9E1B32]/5"
            >
              Retry
            </button>
          </div>
        )}

        {isEngineering ? (
          route.engTab === "pipeline" ? (
            <PipelineModelsView
              benchmark={benchmark}
              onOpenStudio={() => {
                navigate("/");
                setTab("studio");
              }}
            />
          ) : (
            <BenchmarkView benchmark={benchmark} />
          )
        ) : tab === "studio" ? (
          <StudioView onCaseProcessed={() => void refreshMeta()} />
        ) : (
          <QuarantineView onQueueChanged={() => void refreshMeta()} />
        )}
      </main>
    </div>
  );
}
