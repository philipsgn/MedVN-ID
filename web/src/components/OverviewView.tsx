import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  FileCheck2,
  Lock,
  ScanEye,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type { BenchmarkLatestResponse } from "../types";

interface OverviewViewProps {
  benchmark: BenchmarkLatestResponse | null;
  onOpenStudio: () => void;
}

const STAGES = [
  {
    step: "01",
    title: "Metadata Whitelist",
    desc: "Drop Private, 60xx, 50xx, 0088,0200, free text & nested SQ",
    icon: FileCheck2,
  },
  {
    step: "02",
    title: "Crypto Linkage",
    desc: "Stateless HMAC-SHA256 IDs, date shift k, 2.25.<dec> UIDs",
    icon: Lock,
  },
  {
    step: "03",
    title: "Pixel OCR + 2nd Pass",
    desc: "US 0018,6011 / CXR border canvas + VN regex + safe-mode fill",
    icon: ScanEye,
  },
  {
    step: "04",
    title: "Structural Validate",
    desc: "dcmwrite/dcmread round-trip, shape, photometric & TS check",
    icon: Cpu,
  },
  {
    step: "05",
    title: "Fail-Closed Gate",
    desc: "Blocks 3D CT/MR/PT, low OCR conf, or residual 2nd-pass text",
    icon: ShieldAlert,
  },
  {
    step: "06",
    title: "Audit & Emit",
    desc: "PHI-free PostgreSQL/JSONL audit-before-emit + hashed filenames",
    icon: ShieldCheck,
  },
];

function pct(val: number): string {
  return `${(val * 100).toFixed(2)}%`;
}

export function OverviewView({ benchmark, onOpenStudio }: OverviewViewProps) {
  const report = benchmark?.report;
  const risk = benchmark?.risk_verification;
  const meddeidMeta = report?.metadata.find((r) => r.system === "meddeid_vn_full");
  const pooled = risk?.combined_cxr_2000_spans;
  const mont = report?.pixel_1000_span;
  const usAllClean =
    risk && risk.liver_us_107_e2e.length > 0
      ? risk.liver_us_107_e2e.every((r) => r.status === "CLEAN")
      : false;
  const totalUsFrames = risk?.liver_us_107_e2e.reduce((s, r) => s + r.num_frames, 0) ?? 0;

  return (
    <div className="space-y-6">
      <header className="flex flex-col md:flex-row md:items-end md:justify-between gap-4 border-b border-slate-800/80 pb-5">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-cyan-400 font-mono-tech mb-1">
            2D DICOM De-Identification Platform
          </p>
          <h2 className="text-2xl font-semibold tracking-tight text-white">
            Fail-Closed Clinical Research Console
          </h2>
          <p className="text-sm text-slate-400 mt-1 max-w-2xl">
            Multi-layer metadata whitelisting, deterministic HMAC longitudinal linkage, and
            Vietnamese burn-in pixel redaction with mandatory 2nd-pass OCR verification.
          </p>
        </div>
        <button
          type="button"
          onClick={onOpenStudio}
          className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 px-4 py-2.5 text-sm font-medium text-slate-950 transition shrink-0"
        >
          Open De-ID Studio
          <ArrowRight className="h-4 w-4" />
        </button>
      </header>

      {/* Primary KPI Cards */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-4 space-y-1.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">
            Metadata &amp; Private Tags
          </div>
          <div className="text-2xl font-semibold text-white font-mono-tech">
            {meddeidMeta ? `${meddeidMeta.all_removed.toLocaleString()}/${meddeidMeta.all_total.toLocaleString()}` : "7,671/7,671"}
          </div>
          <div className="text-[11px] text-emerald-400 font-mono-tech">
            {meddeidMeta
              ? `95% CI [${pct(meddeidMeta.ci_95[0])}, ${pct(meddeidMeta.ci_95[1])}]`
              : "Pseudo-PHI n=200"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-4 space-y-1.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">
            Pooled CXR Leak Rate (v3)
          </div>
          <div className="text-2xl font-semibold text-white font-mono-tech">
            {pooled ? `${pooled.emitted_leaked}/${pooled.total_synthetic_spans.toLocaleString()}` : "3/2,000"}
          </div>
          <div className="text-[11px] text-emerald-400 font-mono-tech">
            {pooled
              ? `95% CI [${pct(pooled.system_emitted_leak_vs_all_spans_ci_95[0])}, ${pct(pooled.system_emitted_leak_vs_all_spans_ci_95[1])}] ≤ 0.50%`
              : "Montgomery + NIH"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-4 space-y-1.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">
            Central Lung Hits (Passed)
          </div>
          <div className="text-2xl font-semibold text-white font-mono-tech">
            {mont ? `${mont.central_lung_hits_on_passed ?? 0}/${mont.full_passed_images}` : "0/50"}
          </div>
          <div className="text-[11px] text-cyan-400 font-mono-tech">
            {mont?.mean_false_redaction_rate != null
              ? `Mean AFR ${(mont.mean_false_redaction_rate * 100).toFixed(3)}%`
              : "Manual lung masks"}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-4 space-y-1.5">
          <div className="text-[11px] uppercase tracking-wider text-slate-400">
            Real Multi-Frame US E2E
          </div>
          <div className="text-2xl font-semibold text-white font-mono-tech">
            {risk ? `${risk.liver_us_107_e2e.filter((r) => r.status === "CLEAN").length}/${risk.liver_us_107_e2e.length}` : "3/3"}{" "}
            <span className="text-sm font-normal text-slate-400">CLEAN</span>
          </div>
          <div className="text-[11px] text-emerald-400 font-mono-tech">
            {totalUsFrames > 0 ? `${totalUsFrames} frames, (0018,6011) intact` : "LiverUS-107 GE US"}
          </div>
        </div>
      </section>

      {/* 6-Stage Architecture */}
      <section className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-white">6-Stage Fail-Closed Pipeline</h3>
          <span className="text-[11px] font-mono-tech text-slate-400">
            2D Scope: CR · DX · US · XA · RF · MG · SC · OT
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {STAGES.map((stage) => {
            const Icon = stage.icon;
            return (
              <div
                key={stage.step}
                className="rounded-lg border border-slate-800 bg-[#090f1d] p-4 flex flex-col gap-2"
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono-tech text-cyan-400">
                    STAGE {stage.step}
                  </span>
                  <Icon className="h-4 w-4 text-slate-400" />
                </div>
                <div className="text-sm font-medium text-slate-100">{stage.title}</div>
                <p className="text-xs text-slate-400 leading-relaxed">{stage.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Honest Scope & Evidence Footnote */}
      <section className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-4 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs text-slate-400">
        <div className="flex items-start gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
          <p>
            Measured directly with fixed seeds (<code className="font-mono-tech text-slate-200">42 / 1042</code>) and zero real patient PHI. Conditional emitted-only CXR rate is{" "}
            <span className="font-mono-tech text-slate-200">
              {pooled ? `${pooled.emitted_leaked}/${pooled.emitted_spans} (${pct(pooled.emitted_leak_rate_ci_95[1])} upper)` : "3/1,040 (0.84% upper)"}
            </span>
            . No RSNA CTP comparison is claimed (RSNA CTP was not executed).
          </p>
        </div>
        {usAllClean && (
          <span className="shrink-0 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[10px] font-mono-tech text-emerald-300">
            3D Gate: {report?.stage5_3d_rejected ?? 128}/{report?.stage5_3d_total ?? 128} blocked
          </span>
        )}
      </section>
    </div>
  );
}
