import { type ChangeEvent, type DragEvent, useState } from "react";
import {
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
}

export function StudioView({ onCaseProcessed }: StudioViewProps) {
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
    <div className="space-y-6">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-800/80 pb-5">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-cyan-400 font-mono-tech mb-1">
            Compliance Diff Inspector
          </p>
          <h2 className="text-2xl font-semibold tracking-tight text-white">De-ID Studio</h2>
          <p className="text-sm text-slate-400 mt-1">
            Upload a synthetic/redistributable 2D <code className="font-mono-tech">.dcm</code> file
            or run the 1-click Vietnamese synthetic phantom demo. Files live in memory for 15 min.
          </p>
        </div>

        <button
          type="button"
          disabled={busy}
          onClick={() => void handleSyntheticDemo()}
          className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 px-4 py-2.5 text-sm font-medium text-slate-950 transition shrink-0"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          Run 1-Click Synthetic VN Demo
        </button>
      </header>

      {/* Controls + Upload Dropzone */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={onDrop}
          className={`lg:col-span-2 rounded-xl border-2 border-dashed p-8 text-center transition ${
            dragActive
              ? "border-cyan-400 bg-cyan-500/10"
              : "border-slate-700 bg-[#0d1424] hover:border-slate-600"
          }`}
        >
          <FileUp className="h-8 w-8 mx-auto text-cyan-400 mb-3" />
          <p className="text-sm font-medium text-white">Drop a 2D DICOM (.dcm) file here</p>
          <p className="text-xs text-slate-400 mt-1">
            Synthetic or redistributable data only — never upload real patient PHI.
          </p>
          <label className="mt-4 inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-4 py-2 text-xs font-medium text-slate-200 cursor-pointer transition">
            Choose File
            <input type="file" accept=".dcm,.dicom" onChange={onFileInput} className="hidden" />
          </label>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-5 space-y-4">
          <h3 className="text-xs uppercase tracking-wider text-slate-400 font-semibold">
            Pipeline Options
          </h3>
          <div className="space-y-2">
            <label className="text-xs text-slate-300 block">OCR Engine</label>
            <div className="grid grid-cols-2 gap-2">
              {(["rapidocr", "noop"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setOcrMode(mode)}
                  className={`rounded-lg border px-3 py-2 text-xs font-mono-tech transition ${
                    ocrMode === mode
                      ? "border-cyan-500/50 bg-cyan-500/15 text-cyan-200"
                      : "border-slate-800 bg-[#090f1d] text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
            <p className="text-[11px] text-slate-500">
              <code className="font-mono-tech">rapidocr</code> runs full border-canvas OCR + 2nd
              pass; <code className="font-mono-tech">noop</code> tests metadata/crypto fast.
            </p>
          </div>

          <label className="flex items-start gap-2.5 text-xs text-slate-300 cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={strictFullImage}
              onChange={(e) => setStrictFullImage(e.target.checked)}
              className="mt-0.5 accent-cyan-500"
            />
            <span>
              Strict full-image scan
              <span className="block text-[11px] text-slate-500">
                Expands active OCR ROI beyond 12% borders / (0018,6011).
              </span>
            </span>
          </label>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-950/30 px-4 py-3 text-xs text-red-200">
          {error}
        </div>
      )}

      {/* Results Inspector */}
      {result && (
        <div className="grid grid-cols-1 xl:grid-cols-5 gap-5">
          {/* Interactive Before / After Pixel Comparison */}
          <div className="xl:col-span-3 rounded-xl border border-slate-800/80 bg-[#0d1424] p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-white">Before / After Pixel Compare</h3>
                <p className="text-[11px] text-slate-400">
                  Drag slider to inspect zero-filled ROI redactions on synthetic/clean preview.
                </p>
              </div>
              {result.status === "CLEAN" ? (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-3 py-1 text-xs font-mono-tech text-emerald-300">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  CLEAN
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/15 px-3 py-1 text-xs font-mono-tech text-amber-300">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  QUARANTINE
                </span>
              )}
            </div>

            {result.has_preview ? (
              <div className="space-y-3">
                <div className="relative aspect-square max-h-[460px] w-full mx-auto overflow-hidden rounded-lg border border-slate-800 bg-black select-none">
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
                    className="absolute top-0 bottom-0 w-0.5 bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.8)] pointer-events-none"
                    style={{ left: `${splitPct}%` }}
                  />
                  <span className="absolute top-2.5 left-2.5 rounded bg-black/75 border border-slate-700 px-2 py-0.5 text-[10px] font-mono-tech text-slate-200">
                    BEFORE
                  </span>
                  <span className="absolute top-2.5 right-2.5 rounded bg-black/75 border border-cyan-500/40 px-2 py-0.5 text-[10px] font-mono-tech text-cyan-200">
                    AFTER
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={splitPct}
                  onChange={(e) => setSplitPct(Number(e.target.value))}
                  className="w-full accent-cyan-400"
                  aria-label="Before and after comparison slider"
                />
              </div>
            ) : (
              <div className="rounded-lg border border-amber-500/25 bg-amber-950/20 p-8 text-center space-y-2">
                <ShieldAlert className="h-8 w-8 mx-auto text-amber-400" />
                <p className="text-sm font-medium text-amber-200">
                  Preview &amp; Download Blocked (Fail-Closed)
                </p>
                <p className="text-xs text-slate-400">
                  Case routed to Quarantine Queue for manual review. No clean DICOM was emitted.
                </p>
              </div>
            )}
          </div>

          {/* PHI-Free Compliance Diff Card */}
          <div className="xl:col-span-2 rounded-xl border border-slate-800/80 bg-[#0d1424] p-5 flex flex-col gap-4">
            <h3 className="text-sm font-semibold text-white">PHI-Free Compliance Diff</h3>

            <dl className="space-y-2.5 text-xs flex-1">
              <Row label="Hashed Case ID" value={result.hashed_case_id} mono />
              <Row label="Profile Version" value={result.profile_version} mono />
              {diff && (
                <>
                  <Row
                    label="Modality / Shape"
                    value={`${diff.modality} · ${diff.columns}×${diff.rows} (${diff.frames_processed}f)`}
                    mono
                  />
                  <Row
                    label="Private Tags Dropped"
                    value={`${diff.private_tags_dropped}/${diff.private_tags_before}`}
                    mono
                  />
                  <Row
                    label="Total Tags Dropped / Kept"
                    value={`${diff.total_tags_dropped} / ${diff.retained_tags}`}
                    mono
                  />
                  <Row
                    label="Date Shift (k days)"
                    value={diff.date_shift_days !== null ? `${diff.date_shift_days} d` : "—"}
                    mono
                  />
                  <Row
                    label="Pseudonymized PatientID"
                    value={diff.pseudonymized_patient_id ?? "Blocked"}
                    mono
                  />
                  <Row
                    label="Pseudonymized Accession"
                    value={diff.pseudonymized_accession ?? "Blocked"}
                    mono
                  />
                  <Row
                    label="Pixels Zeroed"
                    value={diff.pixels_zeroed !== undefined ? diff.pixels_zeroed.toLocaleString() : "—"}
                    mono
                  />
                  <Row label="BurnedInAnnotation (0028,0301)" value={diff.burned_in_annotation} mono />
                </>
              )}
            </dl>

            {result.reasons.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[11px] uppercase tracking-wider text-amber-400 font-semibold">
                  Quarantine Triggers
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {result.reasons.map((reason) => (
                    <span
                      key={reason}
                      className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-mono-tech text-amber-200"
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
                className="mt-2 inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 px-4 py-2.5 text-xs font-semibold text-slate-950 transition"
              >
                <Download className="h-4 w-4" />
                Download Clean DICOM ({result.hashed_case_id}.dcm)
              </a>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-slate-800/60 pb-2">
      <dt className="text-slate-400 shrink-0">{label}</dt>
      <dd className={`text-slate-100 text-right truncate ${mono ? "font-mono-tech text-[11px]" : ""}`}>
        {value}
      </dd>
    </div>
  );
}
