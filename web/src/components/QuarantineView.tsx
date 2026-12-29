import { useCallback, useEffect, useState } from "react";
import { Check, CheckCircle2, RefreshCw, ShieldAlert, Tag, X } from "lucide-react";
import { fetchQuarantine, submitQuarantineReview, toUserErrorMessage } from "../api";
import { formatReasonLabel, formatReviewReasonLabel } from "../labels";
import type { QuarantineItem } from "../types";

interface QuarantineViewProps {
  onQueueChanged: () => void;
}

const REASON_CODES = [
  "manual_review_verified",
  "manual_review_approved",
  "manual_review_rejected",
  "manual_reject_3d",
  "manual_reject_phi",
  "manual_review",
] as const;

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
      setFeedback(`${caseId} · ${decision}`);
      await load();
      onQueueChanged();
    } catch (err) {
      setFeedback(toUserErrorMessage(err, "Unable to submit review"));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="fg-enter flex items-center justify-between gap-4">
        <h1 className="font-editorial text-3xl sm:text-4xl font-medium tracking-tight text-[#141C18]">
          Quarantine
        </h1>
        <button
          type="button"
          onClick={() => void load()}
          aria-label="Refresh queue"
          className="cursor-pointer fg-press nw-glass min-h-[40px] inline-flex items-center gap-2 rounded-full px-4 text-xs font-medium text-[#143D2B]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} strokeWidth={1.6} />
          Refresh
        </button>
      </div>

      <div className="fg-enter-d1 nw-glass rounded-full px-4 py-1.5 flex items-center gap-2.5 max-w-md">
        <Tag className="h-4 w-4 text-[#7C5A14] shrink-0" strokeWidth={1.6} />
        <select
          id="reason-code"
          value={reasonCode}
          onChange={(e) => setReasonCode(e.target.value)}
          aria-label="Review reason code"
          className="w-full min-h-[34px] bg-transparent text-xs font-mono-tech text-[#141C18] focus:outline-none cursor-pointer"
        >
          {REASON_CODES.map((code) => (
            <option key={code} value={code}>
              {formatReviewReasonLabel(code)}
            </option>
          ))}
        </select>
      </div>

      {feedback && (
        <div
          role="status"
          className="nw-glass-soft rounded-full px-4 py-2 text-xs text-[#143D2B] font-mono-tech inline-flex items-center gap-2"
        >
          <CheckCircle2 className="h-3.5 w-3.5 text-[#1E7A50]" strokeWidth={1.6} />
          {feedback}
        </div>
      )}

      {items.length === 0 ? (
        <div className="fg-enter-d2 nw-glass rounded-3xl py-16 px-6 text-center space-y-2.5">
          <div className="mx-auto h-12 w-12 rounded-2xl bg-white/80 border border-white flex items-center justify-center shadow-xs">
            <ShieldAlert className="h-5 w-5 text-[#52635B]" strokeWidth={1.5} />
          </div>
          <p className="font-editorial text-2xl font-medium text-[#141C18]">Queue clear</p>
        </div>
      ) : (
        <div className="fg-enter-d2 space-y-3">
          {items.map((item) => (
            <div
              key={item.hashed_case_id}
              className="nw-glass rounded-3xl p-4 sm:px-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div className="space-y-1.5 min-w-0">
                <span className="font-mono-tech text-sm font-medium text-[#141C18] block truncate">
                  {item.hashed_case_id}
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {item.reasons.map((r) => (
                    <span
                      key={r}
                      className="rounded-full border border-[#9E1B32]/25 bg-[#9E1B32]/10 px-2.5 py-0.5 text-[10px] font-mono-tech text-[#7F1528]"
                    >
                      {formatReasonLabel(r)}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled={busyId === item.hashed_case_id}
                  onClick={() => void handleReview(item.hashed_case_id, "approve")}
                  className="cursor-pointer fg-press min-h-[38px] inline-flex items-center gap-1.5 rounded-full bg-[#143D2B] hover:bg-[#1E563D] px-4 text-xs font-medium text-[#FAF7F2] disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5 text-[#E5C170]" strokeWidth={1.8} />
                  Approve
                </button>
                <button
                  type="button"
                  disabled={busyId === item.hashed_case_id}
                  onClick={() => void handleReview(item.hashed_case_id, "reject")}
                  className="cursor-pointer fg-press min-h-[38px] inline-flex items-center gap-1.5 rounded-full bg-[#9E1B32] hover:bg-[#7F1528] px-4 text-xs font-medium text-[#FAF7F2] disabled:opacity-50"
                >
                  <X className="h-3.5 w-3.5" strokeWidth={1.8} />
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
