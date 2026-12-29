const QUARANTINE_REASON_LABELS: Record<string, string> = {
  CORRUPT_INPUT: "Invalid or unreadable DICOM",
  UNSUPPORTED_MODALITY: "Unsupported 3D modality",
  UNKNOWN_TAG_REVIEW: "Unrecognized metadata tag",
  MISSING_OR_INVALID_KEY: "Service key unavailable",
  VR_LENGTH_OVERFLOW: "Metadata field limit exceeded",
  LOW_OCR_CONFIDENCE: "Low text confidence",
  RESIDUAL_TEXT_SECOND_PASS: "Needs visual review",
  PIXEL_DECODE_OR_OCR_ERROR: "Scan verification error",
  VALIDATION_FAILED: "Output validation failed",
  AUDIT_WRITE_FAILED: "Audit logging error",
};

const REVIEW_REASON_LABELS: Record<string, string> = {
  manual_review_verified: "Verified clean",
  manual_review_approved: "Approved for release",
  manual_review_rejected: "Rejected after review",
  manual_reject_3d: "Rejected — unsupported 3D",
  manual_reject_phi: "Rejected — residual identifiers",
  manual_review: "General review",
};

export function formatReasonLabel(code: string): string {
  return QUARANTINE_REASON_LABELS[code] ?? "Manual review required";
}

export function formatReviewReasonLabel(code: string): string {
  return REVIEW_REASON_LABELS[code] ?? "Manual review";
}
