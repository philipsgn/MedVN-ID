import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  Cpu,
  Database,
  FileCheck2,
  HardDrive,
  Lock,
  RefreshCw,
  ScanEye,
  Server,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";
import { fetchMetrics } from "../api";
import type { BenchmarkLatestResponse, MetricsResponse } from "../types";

interface PipelineModelsViewProps {
  benchmark: BenchmarkLatestResponse | null;
  onOpenStudio: () => void;
}

const STAGES = [
  {
    step: "01",
    title: "Metadata Whitelist",
    desc: "Drops Private, 60xx, 50xx, 0088,0200, free text & nested SQ",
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
    desc: "US (0018,6011) / CXR border canvas + VN regex + zero-fill",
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

const INFRA = [
  { name: "FastAPI", role: "In-memory HTTP API (15m TTL)", icon: Server },
  { name: "pynetdicom", role: "C-STORE SCP hospital ingest", icon: Workflow },
  { name: "Celery + Redis", role: "Async batch job queue", icon: Cpu },
  { name: "PostgreSQL", role: "PHI-free audit ledger", icon: Database },
  { name: "MinIO", role: "Clean DICOM object store", icon: HardDrive },
];

export function PipelineModelsView({ benchmark, onOpenStudio }: PipelineModelsViewProps) {
  const report = benchmark?.report;
  const pooled = benchmark?.risk_verification?.combined_cxr_2000_spans;
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [loadingMetrics, setLoadingMetrics] = useState(false);

  const loadMetrics = () => {
    setLoadingMetrics(true);
    fetchMetrics()
      .then(setMetrics)
      .catch(() => setMetrics(null))
      .finally(() => setLoadingMetrics(false));
  };

  useEffect(() => {
    loadMetrics();
  }, []);

  return (
    <div className="space-y-8">
      <header className="fg-enter flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-[#E2DACB] pb-6">
        <div className="space-y-1.5 max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#143D2B]/25 bg-[#143D2B]/8 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#143D2B]">
            Data Engineering · AI/ML Stack
          </div>
          <h1 className="font-editorial text-4xl font-medium tracking-tight text-[#141C18]">
            Pipeline &amp; AI Models
          </h1>
          <p className="text-sm text-[#4A5D54]">
            Deterministic privacy engineering at Stages 1, 2, 4, 5, and 6 paired with pluggable
            Stage 3 CPU OCR and optional Kaggle GPU T4 ONNX burn-in detection.
          </p>
        </div>
        <button
          type="button"
          onClick={onOpenStudio}
          className="cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-2 rounded-xl bg-[#143D2B] hover:bg-[#1E563D] px-4 text-xs font-bold text-[#FAF7F2] shrink-0"
        >
          Open De-ID Workspace
          <ArrowRight className="h-4 w-4 text-[#E5C170]" />
        </button>
      </header>

      {/* 6-Stage Data Engineering Topology */}
      <section className="fg-enter-d1 nw-card rounded-2xl p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
            6-Stage Fail-Closed Topology
          </h2>
          <span className="text-[11px] font-mono-tech text-[#4A5D54] bg-[#F2ECE1] border border-[#E2DACB] px-3 py-1 rounded-full">
            2D Scope: CR · DX · US · XA · RF · MG · SC · OT
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {STAGES.map((stage) => {
            const Icon = stage.icon;
            return (
              <div
                key={stage.step}
                className="rounded-xl border border-[#E2DACB] bg-[#FAF7F2] p-4 flex flex-col gap-2"
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono-tech font-semibold text-[#9E1B32]">
                    STAGE {stage.step}
                  </span>
                  <Icon className="h-4 w-4 text-[#143D2B]" />
                </div>
                <div className="font-editorial text-lg font-medium text-[#141C18]">
                  {stage.title}
                </div>
                <p className="text-xs text-[#4A5D54] leading-relaxed">{stage.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Stage 3 AI/ML Model Registry */}
      <section className="fg-enter-d2 space-y-4">
        <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
          Stage 3 AI / ML Model Registry
        </h2>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Active CPU Engine */}
          <article className="nw-card rounded-2xl p-6 space-y-4 border-t-4 border-t-[#143D2B]">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#143D2B]/10 border border-[#143D2B]/25 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#143D2B]">
                  Active · CPU Production
                </span>
                <h3 className="font-editorial text-2xl font-medium text-[#141C18] mt-2">
                  RapidOCR 1.4.4 + Border Canvas (v3)
                </h3>
              </div>
              <ScanEye className="h-6 w-6 text-[#143D2B] shrink-0" />
            </div>
            <p className="text-sm text-[#4A5D54] leading-relaxed">
              Pre-trained ONNX OCR running on CPU with zero-padded stacked top/bottom border strips
              (prevents 96×800 upscaling explosion) and mandatory 2nd-pass residual verification.
            </p>
            <div className="grid grid-cols-2 gap-3 pt-1 font-mono-tech text-xs">
              <div className="rounded-xl bg-[#F2ECE1] border border-[#E2DACB] p-3">
                <div className="text-[10px] text-[#4A5D54] uppercase">Pooled Leak (2k)</div>
                <div className="text-sm font-semibold text-[#143D2B] mt-0.5">
                  {pooled
                    ? `${pooled.emitted_leaked}/${pooled.total_synthetic_spans} (${(pooled.system_emitted_leak_vs_all_spans_ci_95[1] * 100).toFixed(2)}% upper)`
                    : "3/2,000 (0.44% upper)"}
                </div>
              </div>
              <div className="rounded-xl bg-[#F2ECE1] border border-[#E2DACB] p-3">
                <div className="text-[10px] text-[#4A5D54] uppercase">CPU Throughput</div>
                <div className="text-sm font-semibold text-[#143D2B] mt-0.5">
                  {report
                    ? `${report.pixel_1000_span.cases_per_minute_cpu_single_pass_est.toFixed(1)} cases/min`
                    : "15.5–17.9 cases/min"}
                </div>
              </div>
            </div>
          </article>

          {/* Kaggle GPU T4 Optional Model */}
          <article className="nw-card rounded-2xl p-6 space-y-4 border-t-4 border-t-[#9E1B32]">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#C89B3C]/18 border border-[#C89B3C]/45 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#7C5A14]">
                  Training Script Ready · Pending Kaggle T4 Run
                </span>
                <h3 className="font-editorial text-2xl font-medium text-[#141C18] mt-2">
                  YOLOv8n Burn-In Detector (ONNX)
                </h3>
              </div>
              <Sparkles className="h-6 w-6 text-[#9E1B32] shrink-0" />
            </div>
            <p className="text-sm text-[#4A5D54] leading-relaxed">
              Targets the remaining 3/3 marker-collision leaks (white-on-black{" "}
              <code className="font-mono-tech">PA</code>,{" "}
              <code className="font-mono-tech">ERECT</code>,{" "}
              <code className="font-mono-tech">(L)</code> overlapping Vietnamese PHI). Export to{" "}
              <code className="font-mono-tech">models/meddeid_burnin_vn_v1.onnx</code> and attach
              via <code className="font-mono-tech">HybridBurnInOcrEngine</code>.
            </p>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3 font-mono-tech text-[11px] text-[#141C18] space-y-1">
              <div className="text-[#4A5D54]"># Run on Kaggle GPU T4 / P100:</div>
              <div>python -m ml.kaggle_train_burnin_detector --epochs 40 --imgsz 800</div>
            </div>
          </article>
        </div>
      </section>

      {/* Live PHI-Free Telemetry */}
      <section className="fg-enter-d3 nw-card rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-[#143D2B]">
            <Activity className="h-4 w-4 text-[#7C5A14]" />
            Live PHI-Free Telemetry (/metrics)
          </div>
          <button
            type="button"
            onClick={loadMetrics}
            disabled={loadingMetrics}
            className="cursor-pointer inline-flex items-center gap-1.5 rounded-full border border-[#E2DACB] bg-[#FAF7F2] px-3 py-1 text-[11px] font-mono-tech text-[#143D2B]"
          >
            <RefreshCw className={`h-3 w-3 ${loadingMetrics ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
        {metrics ? (
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs font-mono-tech">
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3">
              <div className="text-[10px] text-[#4A5D54] uppercase">Processed</div>
              <div className="text-base font-semibold text-[#141C18] mt-0.5">
                {metrics.total_processed}
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3">
              <div className="text-[10px] text-[#4A5D54] uppercase">Clean / Quar.</div>
              <div className="text-base font-semibold text-[#143D2B] mt-0.5">
                {metrics.by_status.CLEAN ?? 0} / {metrics.by_status.QUARANTINE ?? 0}
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3">
              <div className="text-[10px] text-[#4A5D54] uppercase">Latency p50 / p95</div>
              <div className="text-base font-semibold text-[#141C18] mt-0.5">
                {metrics.latency_ms.p50.toFixed(0)} / {metrics.latency_ms.p95.toFixed(0)} ms
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3">
              <div className="text-[10px] text-[#4A5D54] uppercase">Private Dropped</div>
              <div className="text-base font-semibold text-[#141C18] mt-0.5">
                {metrics.total_private_tags_dropped}
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3">
              <div className="text-[10px] text-[#4A5D54] uppercase">Store Active</div>
              <div className="text-base font-semibold text-[#141C18] mt-0.5">
                {metrics.store.entries} ({metrics.store.batch_entries ?? 0} zip ·{" "}
                {(metrics.store.bytes / 1024).toFixed(0)} KB)
              </div>
            </div>
          </div>
        ) : (
          <p className="text-xs text-[#4A5D54]">Telemetry unavailable (start FastAPI backend).</p>
        )}
      </section>

      {/* Data Engineering Infrastructure Strip */}
      <section className="fg-enter-d3 nw-card-parchment rounded-2xl p-5 space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-[0.14em] text-[#4A5D54]">
          Service &amp; Infrastructure Stack
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {INFRA.map((svc) => {
            const Icon = svc.icon;
            return (
              <div
                key={svc.name}
                className="rounded-xl bg-white border border-[#E2DACB] p-3.5 space-y-1"
              >
                <div className="flex items-center gap-2 text-xs font-bold text-[#143D2B]">
                  <Icon className="h-3.5 w-3.5 text-[#7C5A14]" />
                  {svc.name}
                </div>
                <p className="text-[11px] text-[#4A5D54]">{svc.role}</p>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
