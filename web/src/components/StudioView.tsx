import { type ChangeEvent, type DragEvent, useState } from "react";
import {
  ArrowUpRight,
  Download,
  FileUp,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { getDownloadUrl, getPreviewUrl, runSyntheticDemo, uploadDicom } from "../api";
import type { DeidentifyResponse, OcrMode } from "../types";

interface StudioViewProps {
  onCaseProcessed: () => void;
  onOpenPipeline: () => void;
}

export function StudioView({ onCaseProcessed, onOpenPipeline }: StudioViewProps) {
  const [ocrMode, setOcrMode] = useState<OcrMode>("rapidocr");
  const [strictFullImage, setStrictFullImage] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DeidentifyResponse | null>(null);
  const [splitPct, setSplitPct] = useState(50);
  const [dragActive, setDragActive] = useState(false);

  const handleFile = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      const res = await uploadDicom(file, ocrMode, strictFullImage);
      setResult(res);
      setSplitPct(50);
      onCaseProcessed();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSyntheticDemo = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await runSyntheticDemo(ocrMode, strictFullImage);
      setResult(res);
      setSplitPct(50);
      onCaseProcessed();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Synthetic demo failed");
    } finally {
      setBusy(false);
    }
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0];
    if (file) {
      void handleFile(file);
    }
  };

  const onFileInput = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      void handleFile(file);
    }
    event.target.value = "";
  };

  const diff = result?.diff_summary;

  return (
    <div className="space-y-8">
      {/* Editorial Product Hero */}
      <header className="fg-enter flex flex-col lg:flex-row lg:items-end justify-between gap-6 border-b border-[#E2DACB] pb-7">
        <div className="space-y-2 max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#C89B3C]/45 bg-[#C89B3C]/12 px-3 py-1 text-[11px] font-bold tracking-wide uppercase text-[#7C5A14]">
            Healthcare Data Engineering · Privacy Pipeline
          </div>
          <h1 className="font-editorial text-4xl sm:text-5xl font-medium tracking-tight text-[#141C18] leading-[1.08]">
            Sanitize 2D DICOMs without losing longitudinal linkage.
          </h1>
          <p className="text-base text-[#4A5D54] leading-relaxed">
            Upload a synthetic X-ray or ultrasound file to strip vendor Private Tags, pseudonymize
            identifiers via <code className="font-mono-tech text-[#143D2B]">HMAC-SHA256</code>, and
            redact Vietnamese burned-in text — failing closed to Quarantine on uncertainty.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSyntheticDemo()}
            className="cursor-pointer fg-press min-h-[48px] inline-flex items-center gap-2 rounded-xl bg-[#9E1B32] hover:bg-[#7F1528] disabled:opacity-55 px-5 text-sm font-bold text-[#FAF7F2] shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#9E1B32] focus-visible:ring-offset-2 focus-visible:ring-offset-[#FAF7F2]"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4 text-[#E5C170]" />}
            Run Synthetic VN Demo
          </button>
          <button
            type="button"
            onClick={onOpenPipeline}
            className="cursor-pointer fg-press min-h-[48px] inline-flex items-center gap-1.5 rounded-xl border border-[#143D2B]/25 bg-white hover:bg-[#F2ECE1] px-4 text-sm font-bold text-[#143D2B] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-2"
          >
            Pipeline &amp; AI Models
            <ArrowUpRight className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Dropzone & Controls */}
      <section className="fg-enter-d1 grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={onDrop}
          className={`lg:col-span-2 rounded-2xl border-2 border-dashed p-8 sm:p-10 text-center transition-colors ${
            dragActive
              ? "border-[#143D2B] bg-[#143D2B]/6"
              : "border-[#CFC4B0] bg-[#F2ECE1]/70 hover:border-[#143D2B]/50"
          }`}
        >
          <div className="mx-auto h-12 w-12 rounded-2xl bg-white border border-[#E2DACB] flex items-center justify-center shadow-xs mb-4">
            <FileUp className="h-6 w-6 text-[#143D2B]" />
          </div>
          <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
            Drop a 2D DICOM (.dcm) file here
          </h2>
          <p className="text-sm text-[#4A5D54] mt-1.5 max-w-md mx-auto">
            Accepts CR, DX, US, XA, RF, MG, SC, and OT. Files stay in memory for 15 minutes only —
            never upload real patient PHI.
          </p>
          <label className="mt-5 cursor-pointer fg-press inline-flex items-center justify-center gap-2 rounded-xl bg-[#143D2B] hover:bg-[#1E563D] px-5 min-h-[44px] text-sm font-bold text-[#FAF7F2] focus-within:ring-2 focus-within:ring-[#143D2B] focus-within:ring-offset-2">
            Browse Local DICOM
            <input type="file" accept=".dcm,.dicom" onChange={onFileInput} className="sr-only" />
          </label>
        </div>

        <aside className="nw-card rounded-2xl p-6 flex flex-col justify-between gap-5">
          <div className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-[0.14em] text-[#4A5D54]">
              Stage 3 Execution Mode
            </h3>
            <div className="grid grid-cols-2 gap-2 rounded-xl bg-[#F2ECE1] p-1 border border-[#E2DACB]">
              {(["rapidocr", "noop"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setOcrMode(mode)}
                  aria-pressed={ocrMode === mode}
                  className={`cursor-pointer fg-press min-h-[44px] rounded-lg text-xs font-mono-tech font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] ${
                    ocrMode === mode
                      ? "bg-[#143D2B] text-[#FAF7F2] shadow-xs"
                      : "text-[#4A5D54] hover:text-[#141C18]"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
            <p className="text-xs text-[#4A5D54] leading-relaxed">
              <strong className="text-[#141C18]">rapidocr</strong> runs full border-canvas OCR plus
              mandatory 2nd-pass check. <strong className="text-[#141C18]">noop</strong> verifies
              metadata whitelisting and crypto linkage rapidly.
            </p>
          </div>

          <label className="flex items-start gap-3 rounded-xl border border-[#E2DACB] bg-[#FAF7F2] p-3.5 cursor-pointer min-h-[44px]">
            <input
              type="checkbox"
              checked={strictFullImage}
              onChange={(e) => setStrictFullImage(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[#143D2B] cursor-pointer"
            />
            <span className="text-xs">
              <span className="font-bold text-[#141C18] block">Strict full-image OCR scan</span>
              <span className="text-[#4A5D54]">
                Scans interior pixels beyond 12% borders and US (0018,6011) regions.
              </span>
            </span>
          </label>
        </aside>
      </section>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-[#9E1B32]/35 bg-[#9E1B32]/8 px-4 py-3 text-sm text-[#7F1528]"
        >
          {error}
        </div>
      )}

      {/* Results Inspector: Obsidian Viewing Bay + Clinical Audit Receipt */}
      {result && (
        <section className="fg-enter-d2 grid grid-cols-1 xl:grid-cols-5 gap-6">
          {/* Dark Radiology Viewing Bay framed inside warm parchment */}
          <div className="xl:col-span-3 rounded-2xl border border-[#143D2B]/20 bg-[#0B0F14] text-[#FAF7F2] p-5 sm:p-6 space-y-4 shadow-md">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-editorial text-xl font-medium text-[#FAF7F2]">
                  Radiology Viewing Bay
                </h3>
                <p className="text-xs text-slate-400">
                  Drag the champagne divider to compare raw input against zero-filled redactions.
                </p>
              </div>
              {result.status === "CLEAN" ? (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/40 bg-emerald-500/15 px-3 py-1 text-xs font-mono-tech font-semibold text-emerald-200">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  CLEAN
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E5C170]/50 bg-[#9E1B32]/40 px-3 py-1 text-xs font-mono-tech font-semibold text-[#F8E7BF]">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  QUARANTINE
                </span>
              )}
            </div>

            {result.has_preview ? (
              <div className="space-y-3">
                <div className="relative aspect-square max-h-[460px] w-full mx-auto overflow-hidden rounded-xl border border-white/10 bg-black select-none">
                  <img
                    src={getPreviewUrl(result.hashed_case_id, "after")}
                    alt="After redaction preview"
                    className="absolute inset-0 h-full w-full object-contain"
                  />
                  <div
                    className="absolute inset-0 overflow-hidden"
                    style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
                  >
                    <img
                      src={getPreviewUrl(result.hashed_case_id, "before")}
                      alt="Before redaction preview"
                      className="h-full w-full object-contain"
                    />
                  </div>
                  <div
                    className="absolute top-0 bottom-0 w-0.5 bg-[#E5C170] shadow-[0_0_10px_rgba(200,155,60,0.9)] pointer-events-none"
                    style={{ left: `${splitPct}%` }}
                  />
                  <span className="absolute top-3 left-3 rounded-md bg-black/75 border border-white/20 px-2.5 py-0.5 text-[10px] font-mono-tech text-slate-200">
                    BEFORE
                  </span>
                  <span className="absolute top-3 right-3 rounded-md bg-[#143D2B]/90 border border-[#C89B3C]/60 px-2.5 py-0.5 text-[10px] font-mono-tech text-[#FAF7F2]">
                    AFTER
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={splitPct}
                  onChange={(e) => setSplitPct(Number(e.target.value))}
                  className="w-full accent-[#C89B3C] cursor-pointer"
                  aria-label="Before and after pixel comparison slider"
                />
              </div>
            ) : (
              <div className="rounded-xl border border-[#C89B3C]/35 bg-[#9E1B32]/15 p-10 text-center space-y-2">
                <ShieldAlert className="h-9 w-9 mx-auto text-[#E5C170]" />
                <p className="font-editorial text-xl text-[#FAF7F2]">
                  Preview &amp; Export Blocked (Fail-Closed)
                </p>
                <p className="text-xs text-slate-300 max-w-sm mx-auto">
                  This case was routed to Quarantine Desk for manual review. No clean DICOM file was
                  emitted.
                </p>
              </div>
            )}
          </div>

          {/* Crisp Cream Clinical Audit Receipt */}
          <aside className="xl:col-span-2 nw-card rounded-2xl p-6 flex flex-col gap-5">
            <div className="border-b border-[#E2DACB] pb-3 flex items-center justify-between">
              <h3 className="font-editorial text-xl font-medium text-[#141C18]">
                PHI-Free Audit Receipt
              </h3>
              <span className="text-[10px] font-mono-tech uppercase tracking-wider text-[#7C5A14] bg-[#C89B3C]/12 border border-[#C89B3C]/35 px-2 py-0.5 rounded-full">
                Stage 5 Gate
              </span>
            </div>

            <dl className="space-y-2.5 text-xs flex-1">
              <ReceiptRow label="Hashed Case ID" value={result.hashed_case_id} mono />
              <ReceiptRow label="Profile Version" value={result.profile_version} mono />
              {diff && (
                <>
                  <ReceiptRow
                    label="Modality / Shape"
                    value={`${diff.modality} · ${diff.columns}×${diff.rows} (${diff.frames_processed}f)`}
                    mono
                  />
                  <ReceiptRow
                    label="Private Tags Stripped"
                    value={`${diff.private_tags_dropped}/${diff.private_tags_before}`}
                    mono
                  />
                  <ReceiptRow
                    label="Tags Dropped / Retained"
                    value={`${diff.total_tags_dropped} / ${diff.retained_tags}`}
                    mono
                  />
                  <ReceiptRow
                    label="Date Shift (k days)"
                    value={diff.date_shift_days !== null ? `${diff.date_shift_days} d` : "—"}
                    mono
                  />
                  <ReceiptRow
                    label="Pseudonymized PatientID"
                    value={diff.pseudonymized_patient_id ?? "Blocked"}
                    mono
                  />
                  <ReceiptRow
                    label="Pseudonymized Accession"
                    value={diff.pseudonymized_accession ?? "Blocked"}
                    mono
                  />
                  <ReceiptRow
                    label="Pixels Zeroed"
                    value={
                      diff.pixels_zeroed !== undefined ? diff.pixels_zeroed.toLocaleString() : "—"
                    }
                    mono
                  />
                  <ReceiptRow
                    label="BurnedInAnnotation (0028,0301)"
                    value={diff.burned_in_annotation}
                    mono
                  />
                </>
              )}
            </dl>

            {result.reasons.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#9E1B32]">
                  Quarantine Triggers
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {result.reasons.map((reason) => (
                    <span
                      key={reason}
                      className="rounded-md border border-[#9E1B32]/30 bg-[#9E1B32]/10 px-2.5 py-1 text-[10px] font-mono-tech font-semibold text-[#7F1528]"
                    >
                      {reason}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {result.status === "CLEAN" && (
              <a
                href={getDownloadUrl(result.hashed_case_id)}
                className="cursor-pointer fg-press min-h-[46px] inline-flex items-center justify-center gap-2 rounded-xl bg-[#143D2B] hover:bg-[#1E563D] px-4 text-xs font-bold text-[#FAF7F2] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] focus-visible:ring-offset-2"
              >
                <Download className="h-4 w-4 text-[#E5C170]" />
                Download Clean DICOM ({result.hashed_case_id}.dcm)
              </a>
            )}
          </aside>
        </section>
      )}
    </div>
  );
}

function ReceiptRow({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-[#E2DACB]/80 pb-2">
      <dt className="text-[#4A5D54] shrink-0">{label}</dt>
      <dd
        className={`text-[#141C18] font-medium text-right truncate ${
          mono ? "font-mono-tech text-[11px]" : ""
        }`}
      >
        {value}
      </dd>
    </div>
  );
}
