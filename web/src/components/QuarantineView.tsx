import { useCallback, useEffect, useState } from "react";
import { Check, RefreshCw, ShieldAlert, X } from "lucide-react";
import { fetchQuarantine, submitQuarantineReview } from "../api";
import type { QuarantineItem } from "../types";

interface QuarantineViewProps {
  onQueueChanged: () => void;
}

export function QuarantineView({ onQueueChanged }: QuarantineViewProps) {
  const [items, setItems] = useState<QuarantineItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [reasonCode, setReasonCode] = useState("manual_review_verified");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchQuarantine();
      setItems(data.items);
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleReview = async (caseId: string, decision: "approve" | "reject") => {
    setBusyId(caseId);
    setFeedback(null);
    try {
      await submitQuarantineReview(caseId, decision, reasonCode.trim() || "manual_review");
      setFeedback(`Resolved ${caseId} (${decision}) — recorded PHI-free.`);
      await load();
      onQueueChanged();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Review failed");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-slate-800/80 pb-5">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-amber-400 font-mono-tech mb-1">
            Manual Review Gate
          </p>
          <h2 className="text-2xl font-semibold tracking-tight text-white">Quarantine Queue</h2>
          <p className="text-sm text-slate-400 mt-1">
            Uncertain or unsupported cases held by Stage 5 fail-closed policy. Decisions record
            hashed IDs and reason codes only (zero PHI).
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 transition shrink-0"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </header>

      <div className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-4 flex flex-col sm:flex-row sm:items-center gap-3">
        <label htmlFor="reason-code" className="text-xs text-slate-300 shrink-0">
          Review Reason Code
        </label>
        <input
          id="reason-code"
          type="text"
          maxLength={64}
          value={reasonCode}
          onChange={(e) => setReasonCode(e.target.value)}
          className="flex-1 rounded-lg border border-slate-700 bg-[#090f1d] px-3 py-1.5 text-xs font-mono-tech text-slate-100 focus:outline-none focus:border-cyan-500"
          placeholder="manual_review_verified"
        />
      </div>

      {feedback && (
        <div className="rounded-lg border border-cyan-500/30 bg-cyan-950/25 px-4 py-2.5 text-xs text-cyan-200 font-mono-tech">
          {feedback}
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-12 text-center space-y-2">
          <ShieldAlert className="h-8 w-8 mx-auto text-slate-600" />
          <p className="text-sm font-medium text-slate-300">No Quarantined Cases</p>
          <p className="text-xs text-slate-500">
            Upload a 3D CT/MR/PT or ambiguous 2D DICOM in De-ID Studio to inspect fail-closed
            quarantine handling.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <div
              key={item.hashed_case_id}
              className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-4 flex flex-col md:flex-row md:items-center justify-between gap-4"
            >
              <div className="space-y-2 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono-tech text-sm text-white truncate">
                    {item.hashed_case_id}
                  </span>
                  <span className="text-[10px] font-mono-tech text-slate-400">
                    {item.profile_version}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {item.reasons.map((r) => (
                    <span
                      key={r}
                      className="rounded border border-amber-500/35 bg-amber-500/12 px-2 py-0.5 text-[10px] font-mono-tech text-amber-300"
                    >
                      {r}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled={busyId === item.hashed_case_id}
                  onClick={() => void handleReview(item.hashed_case_id, "approve")}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 hover:bg-emerald-500/25 px-3 py-1.5 text-xs font-medium text-emerald-200 disabled:opacity-50 transition"
                >
                  <Check className="h-3.5 w-3.5" />
                  Approve
                </button>
                <button
                  type="button"
                  disabled={busyId === item.hashed_case_id}
                  onClick={() => void handleReview(item.hashed_case_id, "reject")}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/15 hover:bg-red-500/25 px-3 py-1.5 text-xs font-medium text-red-200 disabled:opacity-50 transition"
                >
                  <X className="h-3.5 w-3.5" />
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
