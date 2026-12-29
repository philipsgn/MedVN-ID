import type {
  BatchDeidentifyResponse,
  BenchmarkLatestResponse,
  DeidentifyResponse,
  HealthResponse,
  MetricsResponse,
  OcrMode,
  QuarantineListResponse,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "/api";

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return parseJson<HealthResponse>(await fetch(`${API_BASE}/health`));
}

export async function uploadDicom(
  file: File,
  ocrMode: OcrMode,
  strictFullImage: boolean,
): Promise<DeidentifyResponse> {
  const form = new FormData();
  form.append("file", file);
  const qs = new URLSearchParams({
    strict_full_image: String(strictFullImage),
  });
  if (ocrMode !== "server_default") {
    qs.set("ocr_mode", ocrMode);
  }
  return parseJson<DeidentifyResponse>(
    await fetch(`${API_BASE}/deidentify?${qs.toString()}`, {
      method: "POST",
      body: form,
    }),
  );
}

export async function runSyntheticDemo(
  ocrMode: OcrMode,
  strictFullImage: boolean,
): Promise<DeidentifyResponse> {
  const qs = new URLSearchParams({
    strict_full_image: String(strictFullImage),
  });
  if (ocrMode !== "server_default") {
    qs.set("ocr_mode", ocrMode);
  }
  return parseJson<DeidentifyResponse>(
    await fetch(`${API_BASE}/demo/synthetic?${qs.toString()}`, {
      method: "POST",
    }),
  );
}

export function getPreviewUrl(hashedCaseId: string, stage: "before" | "after"): string {
  return `${API_BASE}/cases/${encodeURIComponent(hashedCaseId)}/preview/${stage}`;
}

export function getDownloadUrl(hashedCaseId: string): string {
  return `${API_BASE}/cases/${encodeURIComponent(hashedCaseId)}/download`;
}

export async function fetchQuarantine(): Promise<QuarantineListResponse> {
  return parseJson<QuarantineListResponse>(await fetch(`${API_BASE}/quarantine`));
}

export async function submitQuarantineReview(
  hashedCaseId: string,
  decision: "approve" | "reject",
  reasonCode: string,
): Promise<{ status: string }> {
  return parseJson<{ status: string }>(
    await fetch(`${API_BASE}/quarantine/${encodeURIComponent(hashedCaseId)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, reason_code: reasonCode }),
    }),
  );
}

export async function fetchBenchmarkLatest(): Promise<BenchmarkLatestResponse> {
  return parseJson<BenchmarkLatestResponse>(await fetch(`${API_BASE}/benchmark/latest`));
}

export async function uploadDicomBatch(
  files: File[],
  ocrMode: OcrMode,
  strictFullImage: boolean,
): Promise<BatchDeidentifyResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  const qs = new URLSearchParams({
    strict_full_image: String(strictFullImage),
  });
  if (ocrMode !== "server_default") {
    qs.set("ocr_mode", ocrMode);
  }
  return parseJson<BatchDeidentifyResponse>(
    await fetch(`${API_BASE}/deidentify/batch?${qs.toString()}`, {
      method: "POST",
      body: form,
    }),
  );
}

export async function downloadBatchZip(batchId: string, batchToken: string): Promise<void> {
  const res = await fetch(`${API_BASE}/batches/${encodeURIComponent(batchId)}/download.zip`, {
    method: "GET",
    headers: { "X-Batch-Token": batchToken },
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${batchId}.zip`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function fetchMetrics(): Promise<MetricsResponse> {
  return parseJson<MetricsResponse>(await fetch(`${API_BASE}/metrics`));
}
