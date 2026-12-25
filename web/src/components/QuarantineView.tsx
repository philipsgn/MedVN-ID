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
      <header className="fg-enter flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-[#E2DACB] pb-6">
        <div className="space-y-1.5 max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#9E1B32]/30 bg-[#9E1B32]/10 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#9E1B32]">
            Stage 5 Fail-Closed Review
          </div>
          <h1 className="font-editorial text-4xl font-medium tracking-tight text-[#141C18]">
            Quarantine Desk
          </h1>
          <p className="text-sm text-[#4A5D54]">
            Cases held due to unsupported 3D modalities, low OCR confidence, or residual 2nd-pass
            text. Decisions log hashed IDs and reason codes only — zero raw PHI.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-2 rounded-xl border border-[#CFC4B0] bg-white hover:bg-[#F2ECE1] px-4 text-xs font-bold text-[#143D2B] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B] shrink-0"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh Queue
        </button>
      </header>

      <div className="fg-enter-d1 nw-card rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center gap-3">
        <label htmlFor="reason-code" className="text-xs font-bold text-[#141C18] shrink-0">
          Review Reason Code
        </label>
        <input
          id="reason-code"
          type="text"
          maxLength={64}
          value={reasonCode}
          onChange={(e) => setReasonCode(e.target.value)}
          className="flex-1 min-h-[44px] rounded-xl border border-[#CFC4B0] bg-[#FAF7F2] px-3.5 text-xs font-mono-tech text-[#141C18] focus:outline-none focus:ring-2 focus:ring-[#143D2B] focus:border-[#143D2B]"
          placeholder="manual_review_verified"
        />
      </div>

      {feedback && (
        <div
          role="status"
          className="rounded-xl border border-[#143D2B]/25 bg-[#143D2B]/8 px-4 py-3 text-xs text-[#143D2B] font-mono-tech font-medium"
        >
          {feedback}
        </div>
      )}

      {items.length === 0 ? (
        <div className="fg-enter-d2 nw-card-parchment rounded-2xl p-12 text-center space-y-2.5">
          <div className="mx-auto h-12 w-12 rounded-2xl bg-white border border-[#E2DACB] flex items-center justify-center">
            <ShieldAlert className="h-6 w-6 text-[#4A5D54]" />
          </div>
          <h2 className="font-editorial text-2xl font-medium text-[#141C18]">Queue is clear</h2>
          <p className="text-sm text-[#4A5D54] max-w-md mx-auto">
            Upload a 3D CT/MR/PT DICOM or an ambiguous 2D scan in De-ID Workspace to inspect
            fail-closed quarantine triage here.
          </p>
        </div>
      ) : (
        <div className="fg-enter-d2 space-y-3">
          {items.map((item) => (
            <div
              key={item.hashed_case_id}
              className="nw-card rounded-2xl p-5 flex flex-col md:flex-row md:items-center justify-between gap-4"
            >
              <div className="space-y-2 min-w-0">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono-tech text-sm font-semibold text-[#141C18] truncate">
                    {item.hashed_case_id}
                  </span>
                  <span className="rounded-full bg-[#F2ECE1] border border-[#E2DACB] px-2.5 py-0.5 text-[10px] font-mono-tech text-[#4A5D54]">
                    {item.profile_version}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {item.reasons.map((r) => (
                    <span
                      key={r}
                      className="rounded-md border border-[#9E1B32]/30 bg-[#9E1B32]/10 px-2.5 py-1 text-[10px] font-mono-tech font-semibold text-[#7F1528]"
                    >
                      {r}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-2.5 shrink-0">
                <button
                  type="button"
                  disabled={busyId === item.hashed_case_id}
                  onClick={() => void handleReview(item.hashed_case_id, "approve")}
                  className="cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-1.5 rounded-xl bg-[#143D2B] hover:bg-[#1E563D] px-4 text-xs font-bold text-[#FAF7F2] disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#143D2B]"
                >
                  <Check className="h-4 w-4 text-[#E5C170]" />
                  Approve
                </button>
                <button
                  type="button"
                  disabled={busyId === item.hashed_case_id}
                  onClick={() => void handleReview(item.hashed_case_id, "reject")}
                  className="cursor-pointer fg-press min-h-[44px] inline-flex items-center gap-1.5 rounded-xl bg-[#9E1B32] hover:bg-[#7F1528] px-4 text-xs font-bold text-[#FAF7F2] disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#9E1B32]"
                >
                  <X className="h-4 w-4" />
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
