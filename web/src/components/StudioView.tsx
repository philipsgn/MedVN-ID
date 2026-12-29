import { type ChangeEvent, type DragEvent, useRef, useState } from "react";
import {
  Binary,
  CalendarClock,
  Download,
  Eraser,
  EyeOff,
  FileKey2,
  Filter,
  Fingerprint,
  FolderOpen,
  Hash,
  Layers,
  Loader2,
  Lock,
  Scan,
  ScanEye,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Tags,
  UploadCloud,
} from "lucide-react";
import {
  downloadBatchZip,
  getDownloadUrl,
  getPreviewUrl,
  runSyntheticDemo,
  uploadDicom,
  uploadDicomBatch,
} from "../api";
import { HeroGlassPlate } from "./HeroGlassPlate";
import type { BatchDeidentifyResponse, DeidentifyResponse, OcrMode } from "../types";

interface StudioViewProps {
  onCaseProcessed: () => void;
}

export function StudioView({ onCaseProcessed }: StudioViewProps) {
  const [ocrMode, setOcrMode] = useState<OcrMode>("server_default");
  const [strictFullImage, setStrictFullImage] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DeidentifyResponse | null>(null);
  const [batchResult, setBatchResult] = useState<BatchDeidentifyResponse | null>(null);
  const [splitPct, setSplitPct] = useState(50);
  const [dragActive, setDragActive] = useState(false);
  const reqSeqRef = useRef(0);

  const handleFiles = async (files: File[]) => {
    if (files.length === 0) return;
    const seq = ++reqSeqRef.current;
    setBusy(true);
    setError(null);
    setResult(null);
    setBatchResult(null);
    try {
      if (files.length === 1) {
        const res = await uploadDicom(files[0], ocrMode, strictFullImage);
        if (seq !== reqSeqRef.current) return;
        setResult(res);
        setSplitPct(50);
      } else {
        const res = await uploadDicomBatch(files, ocrMode, strictFullImage);
        if (seq !== reqSeqRef.current) return;
        setBatchResult(res);
      }
      onCaseProcessed();
    } catch (err) {
      if (seq !== reqSeqRef.current) return;
      setResult(null);
      setBatchResult(null);
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      if (seq === reqSeqRef.current) {
        setBusy(false);
      }
    }
  };

  const handleSyntheticDemo = async () => {
    const seq = ++reqSeqRef.current;
    setBusy(true);
    setError(null);
    setResult(null);
    setBatchResult(null);
    try {
      const res = await runSyntheticDemo(ocrMode, strictFullImage);
      if (seq !== reqSeqRef.current) return;
      setResult(res);
      setSplitPct(50);
      onCaseProcessed();
    } catch (err) {
      if (seq !== reqSeqRef.current) return;
      setResult(null);
      setBatchResult(null);
      setError(err instanceof Error ? err.message : "Synthetic demo failed");
    } finally {
      if (seq === reqSeqRef.current) {
        setBusy(false);
      }
    }
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragActive(false);
    const files = Array.from(event.dataTransfer.files ?? []);
    if (files.length > 0) {
      void handleFiles(files);
    }
  };

  const onFileInput = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    if (files.length > 0) {
      void handleFiles(files);
    }
    event.target.value = "";
  };

  const diff = result?.diff_summary;

  return (
    <div className="space-y-6">
      {/* Translucent Editorial Glass Hero Banner */}
      <section className="fg-enter nw-glass relative overflow-hidden rounded-3xl min-h-[210px] flex items-center">
        <HeroGlassPlate />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-r from-[#FAF7F2]/90 via-[#FAF7F2]/55 to-transparent pointer-events-none"
        />

        <div className="relative z-10 p-7 sm:p-10 space-y-5 max-w-xl">
          <div className="space-y-2">
            <h1 className="font-editorial text-4xl sm:text-[44px] font-medium tracking-tight text-[#141C18] leading-[1.06]">
              2D DICOM Privacy
            </h1>
            <div className="flex flex-wrap items-center gap-2">
              <FeaturePill icon={Filter} label="Whitelist" />
              <FeaturePill icon={Lock} label="HMAC" />
              <FeaturePill icon={ScanEye} label="2-Pass OCR" />
            </div>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSyntheticDemo()}
            className="cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-2 rounded-full bg-[#9E1B32] hover:bg-[#7F1528] disabled:opacity-55 px-6 text-sm font-medium text-[#FAF7F2] shadow-[0_8px_22px_-8px_rgba(158,27,50,0.55)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#9E1B32] focus-visible:ring-offset-2"
          >
            {busy ? (
              <Loader2 className="h-4 w-4 animate-spin" strokeWidth={1.6} />
            ) : (
              <Sparkles className="h-4 w-4 text-[#F3DC9E]" strokeWidth={1.6} />
            )}
            Synthetic Demo
          </button>
        </div>
      </section>

      {/* Airy Translucent Dropzone + Inline Icon Control Strip */}
      <section className="fg-enter-d1 nw-glass rounded-3xl p-4 sm:p-5 space-y-4">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={onDrop}
          className={`rounded-2xl border border-dashed px-6 py-10 flex flex-col sm:flex-row items-center justify-between gap-5 transition-colors ${
            dragActive
              ? "border-[#143D2B] bg-[#143D2B]/[0.06]"
              : "border-[#143D2B]/20 bg-white/45 hover:border-[#143D2B]/40"
          }`}
        >
          <div className="flex items-center gap-4">
            <div className="h-12 w-12 rounded-2xl bg-white/85 border border-white flex items-center justify-center shadow-xs shrink-0">
              <UploadCloud className="h-6 w-6 text-[#143D2B]" strokeWidth={1.5} />
            </div>
            <div>
              <p className="font-editorial text-2xl font-medium text-[#141C18] leading-tight">
                Drop .dcm file(s)
              </p>
              <p className="text-xs text-[#52635B] font-mono-tech mt-0.5">
                Single preview or multi-file atomic study batch (.zip)
              </p>
            </div>
          </div>

          <label className="cursor-pointer fg-press min-h-[42px] inline-flex items-center gap-2 rounded-full bg-[#143D2B] hover:bg-[#1E563D] px-5 text-xs font-medium text-[#FAF7F2] shrink-0 focus-within:ring-2 focus-within:ring-[#143D2B] focus-within:ring-offset-2">
            <FolderOpen className="h-4 w-4 text-[#E5C170]" strokeWidth={1.6} />
            Browse
            <input
              type="file"
              accept=".dcm,.dicom"
              multiple
              onChange={onFileInput}
              className="sr-only"
            />
          </label>
        </div>

        {/* Slender Icon Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-1">
          <div className="inline-flex items-center gap-1 rounded-full bg-[#143D2B]/[0.05] p-1">
            {(["server_default", "rapidocr", "hybrid_onnx"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setOcrMode(mode)}
                aria-pressed={ocrMode === mode}
                title={
                  mode === "server_default"
                    ? "Use server-configured MEDDEID_OCR_MODE"
                    : mode === "rapidocr"
                      ? "Run border-canvas RapidOCR + mandatory 2nd-pass check"
                      : "Run RapidOCR + optional YOLOv8n ONNX detector (fail-closed if missing)"
                }
                className={`cursor-pointer fg-press min-h-[34px] inline-flex items-center gap-1.5 rounded-full px-3.5 text-xs font-mono-tech ${
                  ocrMode === mode
                    ? "bg-white text-[#143D2B] font-semibold shadow-xs"
                    : "text-[#52635B] hover:text-[#141C18]"
                }`}
              >
                <ScanEye className="h-3.5 w-3.5" strokeWidth={1.6} />
                {mode === "server_default"
                  ? "Default"
                  : mode === "rapidocr"
                    ? "RapidOCR"
                    : "Hybrid ONNX"}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setStrictFullImage((v) => !v)}
            aria-pressed={strictFullImage}
            title="Expand OCR scan beyond 12% borders and US (0018,6011) regions"
            className={`cursor-pointer fg-press min-h-[36px] inline-flex items-center gap-2 rounded-full border px-4 text-xs font-medium ${
              strictFullImage
                ? "border-[#143D2B]/35 bg-[#143D2B] text-[#FAF7F2]"
                : "border-[#143D2B]/12 bg-white/60 text-[#52635B] hover:text-[#141C18]"
            }`}
          >
            <Scan className="h-3.5 w-3.5" strokeWidth={1.6} />
            Full Scan
          </button>
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="nw-glass-soft rounded-2xl border border-[#9E1B32]/30 px-4 py-3 text-xs text-[#7F1528] flex items-center gap-2"
        >
          <ShieldAlert className="h-4 w-4 shrink-0 text-[#9E1B32]" strokeWidth={1.6} />
          {error}
        </div>
      )}

      {/* Results: Translucent Viewing Bay + Minimal Icon Receipt */}
      {result && (
        <section className="fg-enter-d2 grid grid-cols-1 xl:grid-cols-5 gap-5">
          <div className="xl:col-span-3 rounded-3xl bg-[#0B0F14] text-[#FAF7F2] p-5 space-y-3 shadow-[0_20px_50px_-24px_rgba(11,15,20,0.45)] border border-white/10">
            <div className="flex items-center justify-between gap-2">
              <span className="font-editorial text-lg font-medium text-[#FAF7F2]/95">
                Pixel Compare
              </span>
              {result.status === "CLEAN" ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 border border-emerald-400/35 px-3 py-1 text-[11px] font-mono-tech text-emerald-200">
                  <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.6} />
                  CLEAN
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#9E1B32]/40 border border-[#E5C170]/45 px-3 py-1 text-[11px] font-mono-tech text-[#F8E7BF]">
                  <ShieldAlert className="h-3.5 w-3.5" strokeWidth={1.6} />
                  QUARANTINE
                </span>
              )}
            </div>

            {result.has_preview ? (
              <div className="space-y-3">
                <div className="relative aspect-square max-h-[440px] w-full mx-auto overflow-hidden rounded-2xl border border-white/10 bg-black select-none">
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
                    className="absolute top-0 bottom-0 w-px bg-[#E5C170] shadow-[0_0_8px_rgba(229,193,112,0.85)] pointer-events-none"
                    style={{ left: `${splitPct}%` }}
                  />
                  <span className="absolute top-3 left-3 rounded-full bg-black/65 backdrop-blur-sm border border-white/15 px-2.5 py-0.5 text-[10px] font-mono-tech text-slate-200">
                    Before
                  </span>
                  <span className="absolute top-3 right-3 rounded-full bg-[#143D2B]/85 backdrop-blur-sm border border-[#E5C170]/45 px-2.5 py-0.5 text-[10px] font-mono-tech text-[#FAF7F2]">
                    After
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={splitPct}
                  onChange={(e) => setSplitPct(Number(e.target.value))}
                  className="w-full accent-[#E5C170] cursor-pointer"
                  aria-label="Before and after comparison slider"
                />
              </div>
            ) : (
              <div className="rounded-2xl border border-[#C89B3C]/25 bg-[#9E1B32]/15 py-16 text-center space-y-2">
                <ShieldAlert className="h-8 w-8 mx-auto text-[#E5C170]" strokeWidth={1.5} />
                <p className="font-editorial text-lg text-[#FAF7F2]">Held in Quarantine</p>
              </div>
            )}
          </div>

          <aside className="xl:col-span-2 nw-glass rounded-3xl p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between border-b border-[#143D2B]/10 pb-3">
              <span className="font-editorial text-lg font-medium text-[#141C18]">Receipt</span>
              <span className="text-[10px] font-mono-tech text-[#52635B]">PHI-free</span>
            </div>

            <dl className="space-y-2.5 text-xs flex-1">
              <ReceiptRow icon={Hash} label="Case" value={result.hashed_case_id} />
              {diff && (
                <>
                  <ReceiptRow
                    icon={Layers}
                    label="Format"
                    value={`${diff.modality} · ${diff.columns}×${diff.rows} (${diff.frames_processed}f)`}
                  />
                  <ReceiptRow
                    icon={EyeOff}
                    label="Private"
                    value={`${diff.private_tags_dropped}/${diff.private_tags_before}`}
                  />
                  <ReceiptRow
                    icon={Tags}
                    label="Tags"
                    value={`-${diff.total_tags_dropped} / ${diff.retained_tags}`}
                  />
                  <ReceiptRow
                    icon={CalendarClock}
                    label="Shift"
                    value={diff.date_shift_days !== null ? `${diff.date_shift_days}d` : "—"}
                  />
                  <ReceiptRow
                    icon={Fingerprint}
                    label="PatientID"
                    value={diff.pseudonymized_patient_id ?? "—"}
                  />
                  <ReceiptRow
                    icon={FileKey2}
                    label="Accession"
                    value={diff.pseudonymized_accession ?? "—"}
                  />
                  <ReceiptRow
                    icon={Eraser}
                    label="Zeroed"
                    value={
                      diff.pixels_zeroed !== undefined ? `${diff.pixels_zeroed.toLocaleString()} px` : "—"
                    }
                  />
                  <ReceiptRow icon={Binary} label="0028,0301" value={diff.burned_in_annotation} />
                </>
              )}
            </dl>

            {result.reasons.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {result.reasons.map((reason) => (
                  <span
                    key={reason}
                    className="rounded-full border border-[#9E1B32]/25 bg-[#9E1B32]/10 px-2.5 py-0.5 text-[10px] font-mono-tech text-[#7F1528]"
                  >
                    {reason}
                  </span>
                ))}
              </div>
            )}

            {result.status === "CLEAN" && (
              <a
                href={getDownloadUrl(result.hashed_case_id)}
                className="cursor-pointer fg-press min-h-[44px] inline-flex items-center justify-center gap-2 rounded-full bg-[#143D2B] hover:bg-[#1E563D] px-5 text-xs font-medium text-[#FAF7F2]"
              >
                <Download className="h-4 w-4 text-[#E5C170]" strokeWidth={1.6} />
                Download .dcm
              </a>
            )}
          </aside>
        </section>
      )}

      {batchResult && (
        <section className="fg-enter-d2 nw-glass rounded-3xl p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#143D2B]/10 pb-4">
            <div>
              <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
                Study Batch &amp; Linkage Proof
              </h2>
              <p className="text-xs font-mono-tech text-[#52635B] mt-0.5">
                {batchResult.batch_id} · {batchResult.item_count} instances · atomic study gate
              </p>
            </div>
            <div className="flex items-center gap-2">
              {batchResult.status === "CLEAN" ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#143D2B]/12 border border-[#143D2B]/25 px-3 py-1 text-xs font-mono-tech text-[#143D2B]">
                  <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.6} />
                  CLEAN ({batchResult.clean_count}/{batchResult.item_count})
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#9E1B32]/12 border border-[#9E1B32]/30 px-3 py-1 text-xs font-mono-tech text-[#7F1528]">
                  <ShieldAlert className="h-3.5 w-3.5" strokeWidth={1.6} />
                  QUARANTINE (no partial ZIP)
                </span>
              )}
              {batchResult.download_ready && batchResult.batch_token && (
                <button
                  type="button"
                  onClick={() => {
                    if (!batchResult.batch_token) return;
                    void downloadBatchZip(batchResult.batch_id, batchResult.batch_token).catch(
                      (err: unknown) => {
                        setError(err instanceof Error ? err.message : "Download failed");
                      },
                    );
                  }}
                  className="cursor-pointer fg-press min-h-[40px] inline-flex items-center gap-2 rounded-full bg-[#143D2B] hover:bg-[#1E563D] px-4 text-xs font-medium text-[#FAF7F2]"
                >
                  <Download className="h-4 w-4 text-[#E5C170]" strokeWidth={1.6} />
                  Download Study (.zip)
                </button>
              )}
            </div>
          </div>

          {batchResult.linkage_summary && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-2xl bg-white/70 border border-[#143D2B]/10 p-3">
                <div className="text-[10px] uppercase tracking-wider text-[#52635B]">Instances</div>
                <div className="font-mono-tech text-lg font-semibold text-[#141C18]">
                  {batchResult.linkage_summary.instance_count}
                </div>
              </div>
              <div className="rounded-2xl bg-white/70 border border-[#143D2B]/10 p-3">
                <div className="text-[10px] uppercase tracking-wider text-[#52635B]">
                  Unique Patients
                </div>
                <div className="font-mono-tech text-lg font-semibold text-[#141C18]">
                  {batchResult.linkage_summary.unique_patients}
                </div>
              </div>
              <div className="rounded-2xl bg-white/70 border border-[#143D2B]/10 p-3">
                <div className="text-[10px] uppercase tracking-wider text-[#52635B]">
                  Multi-Visit
                </div>
                <div className="font-mono-tech text-lg font-semibold text-[#141C18]">
                  {batchResult.linkage_summary.multi_visit_patients}
                </div>
              </div>
              <div className="rounded-2xl bg-white/70 border border-[#143D2B]/10 p-3">
                <div className="text-[10px] uppercase tracking-wider text-[#52635B]">
                  Δ Days Preserved
                </div>
                <div className="font-mono-tech text-lg font-semibold text-[#143D2B]">
                  {batchResult.linkage_summary.delta_days_preserved === null
                    ? "N/A"
                    : batchResult.linkage_summary.delta_days_preserved
                      ? "YES"
                      : "NO"}
                </div>
              </div>
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono-tech">
              <thead>
                <tr className="border-b border-[#143D2B]/10 text-[#52635B]">
                  <th className="py-2 pr-3">Generated File</th>
                  <th className="py-2 pr-3">Modality</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Private Stripped</th>
                  <th className="py-2">Reasons</th>
                </tr>
              </thead>
              <tbody>
                {batchResult.items.map((item) => (
                  <tr key={item.filename} className="border-b border-[#143D2B]/[0.06]">
                    <td className="py-2 pr-3 text-[#141C18]">{item.filename}</td>
                    <td className="py-2 pr-3 text-[#52635B]">{item.modality}</td>
                    <td className="py-2 pr-3">{item.status}</td>
                    <td className="py-2 pr-3">{item.private_tags_dropped}</td>
                    <td className="py-2 text-[#7F1528]">
                      {item.reasons.length > 0 ? item.reasons.join(", ") : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

function FeaturePill({ icon: Icon, label }: { icon: typeof Filter; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-white/75 backdrop-blur-sm border border-white/90 px-3 py-1 text-[11px] font-medium text-[#143D2B] shadow-xs">
      <Icon className="h-3.5 w-3.5 text-[#7C5A14]" strokeWidth={1.6} />
      {label}
    </span>
  );
}

function ReceiptRow({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Hash;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-[#143D2B]/[0.07] pb-2">
      <dt className="inline-flex items-center gap-2 text-[#52635B] shrink-0">
        <Icon className="h-3.5 w-3.5 text-[#143D2B]/70" strokeWidth={1.6} />
        {label}
      </dt>
      <dd className="text-[#141C18] font-mono-tech text-[11px] text-right truncate">{value}</dd>
    </div>
  );
}
