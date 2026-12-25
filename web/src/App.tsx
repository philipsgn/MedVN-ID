import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  ArrowLeft,
  ClipboardCheck,
  Clock,
  GitBranch,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  Snowflake,
} from "lucide-react";
import { fetchBenchmarkLatest, fetchHealth, fetchQuarantine } from "./api";
import { BenchmarkView } from "./components/BenchmarkView";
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
  const [snowEnabled, setSnowEnabled] = useState(true);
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

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-[#141C18] nw-paper-bg flex flex-col relative">
      <SnowfallLayer enabled={snowEnabled} />

      {/* Deep Pine Compliance Ribbon */}
      <div className="bg-[#143D2B] text-[#FAF7F2] border-b border-[#C89B3C]/35 px-4 py-2 text-xs flex items-center justify-center gap-2.5">
        <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-[#E5C170]" />
        <p className="leading-snug text-center max-w-6xl">{banner}</p>
      </div>

      {/* Nordic Editorial Top Header */}
      <header className="sticky top-0 z-30 border-b border-[#E2DACB] bg-[#FAF7F2]/92 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3 flex flex-wrap items-center justify-between gap-3">
          {/* Brand Mark */}
          <button
            type="button"
            onClick={() => {
              navigate("/");
              setTab("studio");
            }}
            className="flex items-center gap-3 text-left cursor-pointer fg-press rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-2 focus-visible:ring-offset-[#FAF7F2] min-h-[44px]"
          >
            <span className="h-10 w-10 rounded-xl bg-[#143D2B] text-[#FAF7F2] flex items-center justify-center shadow-[0_2px_0_#C89B3C_inset] border border-[#1E563D]">
              <ShieldCheck className="h-5 w-5 text-[#E5C170]" />
            </span>
            <span>
              <span className="block font-editorial text-lg font-semibold leading-none text-[#141C18] tracking-tight">
                MedDeID-VN
              </span>
              <span className="block text-[11px] font-mono-tech text-[#4A5D54] mt-1">
                {isEngineering
                  ? "Engineering & QA Console"
                  : `${health?.profile_version ?? "vn_strict_v1@1.0.0"} · Winter Ed.`}
              </span>
            </span>
          </button>

          {/* Navigation: strictly 2 operational tabs on /, 2 internal tabs on /engineering */}
          <nav
            aria-label="Primary navigation"
            className="flex flex-wrap items-center gap-1 rounded-2xl bg-[#F2ECE1] border border-[#E2DACB] p-1 order-3 lg:order-2 w-full lg:w-auto justify-center"
          >
            {isEngineering ? (
              <>
                <button
                  type="button"
                  onClick={() => {
                    navigate("/");
                    setTab("studio");
                  }}
                  className="cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-1.5 rounded-xl px-3 text-xs font-bold text-[#4A5D54] hover:text-[#141C18] hover:bg-white/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B]"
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
                      className={`cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-2 rounded-xl px-3.5 text-xs font-bold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-1 ${
                        active
                          ? "bg-[#143D2B] text-[#FAF7F2] shadow-sm"
                          : "text-[#4A5D54] hover:text-[#141C18] hover:bg-white/70"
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
                    className={`cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-2 rounded-xl px-4 text-xs font-bold tracking-tight focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-1 ${
                      active
                        ? "bg-[#143D2B] text-[#FAF7F2] shadow-sm"
                        : "text-[#4A5D54] hover:text-[#141C18] hover:bg-white/70"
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

          {/* Runtime Controls */}
          <div className="flex items-center gap-2 order-2 lg:order-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 min-h-[36px] text-[11px] font-bold ${
                health && !apiError
                  ? "border-[#143D2B]/25 bg-[#143D2B]/8 text-[#143D2B]"
                  : "border-[#9E1B32]/30 bg-[#9E1B32]/10 text-[#9E1B32]"
              }`}
            >
              <Activity className="h-3.5 w-3.5" />
              {health && !apiError ? "API Online" : "API Offline"}
            </span>
            <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-[#E2DACB] bg-white px-3 min-h-[36px] text-[11px] font-mono-tech text-[#4A5D54]">
              <Clock className="h-3.5 w-3.5 text-[#7C5A14]" />
              {ttlMin}m TTL
            </span>
            <button
              type="button"
              onClick={() => setSnowEnabled((prev) => !prev)}
              aria-pressed={snowEnabled}
              aria-label={snowEnabled ? "Disable winter snowfall" : "Enable winter snowfall"}
              title={snowEnabled ? "Turn off snowfall" : "Turn on snowfall"}
              className={`cursor-pointer fg-press min-h-[44px] min-w-[44px] rounded-xl border flex items-center justify-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] ${
                snowEnabled
                  ? "border-[#C89B3C]/60 bg-[#C89B3C]/15 text-[#7C5A14]"
                  : "border-[#E2DACB] bg-white text-[#4A5D54] hover:text-[#141C18]"
              }`}
            >
              <Snowflake className="h-4 w-4" />
            </button>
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

      <footer className="border-t border-[#E2DACB] bg-[#F2ECE1]/60 mt-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs text-[#4A5D54]">
          <p>
            <strong className="text-[#143D2B] font-editorial text-sm">MedDeID-VN</strong> · 2D
            DICOM Privacy Workspace · Zero real patient PHI.
          </p>
          <p className="font-mono-tech text-[11px]">
            In-memory {ttlMin}m auto-delete · Synthetic / redistributable data only
          </p>
        </div>
      </footer>
    </div>
  );
}
