export type NavTab = "studio" | "quarantine";

export type EngineeringTab = "pipeline" | "verification";

export type OcrMode = "server_default" | "rapidocr" | "hybrid_onnx";

export interface HealthResponse {
  status: string;
  profile_version: string;
  ttl_seconds: number;
  in_memory_only: boolean;
  banner: string;
}

export interface DiffSummary {
  modality: string;
  rows: number;
  columns: number;
  frames_processed: number;
  pixels_zeroed?: number;
  boxes_redacted?: number;
  burned_in_annotation: string;
  private_tags_dropped: number;
  private_tags_before: number;
  total_tags_dropped: number;
  retained_tags: number;
  pseudonymized_patient_id: string | null;
  pseudonymized_accession: string | null;
  date_shift_days: number | null;
}

export interface DeidentifyResponse {
  hashed_case_id: string;
  study_group_id?: string | null;
  profile_version: string;
  status: "CLEAN" | "QUARANTINE";
  reasons: string[];
  has_preview: boolean;
  diff_summary: DiffSummary | null;
  ttl_seconds: number;
  banner: string;
}

export interface BatchItemSummary {
  filename: string;
  modality: string;
  status: "CLEAN" | "QUARANTINE";
  reasons: string[];
  private_tags_dropped: number;
  total_tags_dropped: number;
  retained_tags: number;
}

export interface LinkageSummary {
  instance_count: number;
  unique_patients: number;
  unique_studies: number;
  multi_visit_patients: number;
  delta_days_preserved: boolean | null;
}

export interface BatchDeidentifyResponse {
  batch_id: string;
  batch_token: string | null;
  profile_version: string;
  status: "CLEAN" | "QUARANTINE";
  download_ready: boolean;
  item_count: number;
  clean_count: number;
  quarantined_count: number;
  reasons: string[];
  items: BatchItemSummary[];
  linkage_summary: LinkageSummary | null;
  ttl_seconds: number;
  banner: string;
}

export interface MetricsResponse {
  total_processed: number;
  by_status: Record<string, number>;
  by_modality: Record<string, number>;
  by_quarantine_reason: Record<string, number>;
  by_ocr_mode: Record<string, number>;
  total_private_tags_dropped: number;
  latency_ms: {
    samples: number;
    p50: number;
    p95: number;
    max: number;
  };
  store: {
    entries: number;
    bytes: number;
    max_entries: number;
    max_total_bytes: number;
    clean_entries: number;
    quarantine_entries: number;
    batch_entries?: number;
  };
  ttl_seconds: number;
  in_memory_only: boolean;
}

export interface QuarantineItem {
  hashed_case_id: string;
  profile_version: string;
  status: "QUARANTINE";
  reasons: string[];
}

export interface QuarantineListResponse {
  items: QuarantineItem[];
  ttl_seconds: number;
  banner: string;
}

export interface MetadataBenchmarkRow {
  system: string;
  version: string;
  std_removed: number;
  std_total: number;
  private_removed: number;
  private_total: number;
  all_removed: number;
  all_total: number;
  recall: number;
  ci_95: [number, number];
  tool_errors: number;
}

export interface PixelBenchmarkData {
  images_evaluated: number;
  total_synthetic_spans: number;
  full_passed_images: number;
  full_quarantined_images: number;
  quarantine_rate_ci_95: [number, number];
  quarantine_reasons: Record<string, number>;
  emitted_spans: number;
  emitted_redacted: number;
  emitted_leaked: number;
  emitted_leak_rate_ci_95: [number, number];
  system_emitted_leak_vs_all_spans_ci_95: [number, number];
  mean_false_redaction_rate?: number;
  max_false_redaction_rate?: number;
  central_lung_hits_on_passed?: number;
  ablation_no_second_pass: {
    passed_images: number;
    emitted_spans: number;
    emitted_leaked: number;
  };
  elapsed_seconds_total: number;
  cases_per_minute_cpu_single_pass_est: number;
  leak_details?: Array<{
    image_index: number;
    filename: string;
    span_index: number;
    span_text: string;
    coverage_ratio: number;
  }>;
}

export interface LiverUsRow {
  filename: string;
  file_size_mb: number;
  num_frames: number;
  pixel_shape: number[];
  transfer_syntax_uid: string;
  photometric_interpretation: string;
  transfer_syntax_preserved: boolean;
  photometric_preserved: boolean;
  private_tags_before: number;
  private_tags_after: number;
  private_tags_removed: number;
  us_roi_count_before: number;
  us_roi_count_after: number;
  us_rois_preserved: boolean;
  stage4_validation_outcome: string;
  status: string;
  reasons: string[];
  elapsed_seconds: number;
}

export interface Tcia2dE2eData {
  dataset: string;
  profile: string;
  files_evaluated: number;
  modalities: Record<string, number>;
  clean_by_modality: Record<string, number>;
  quarantined_by_modality: Record<string, number>;
  clean_count: number;
  clean_rate_ci_95: [number, number];
  quarantined_count: number;
  quarantine_rate_ci_95: [number, number];
  quarantine_reasons: Record<string, number>;
  private_tags_before_on_clean: number;
  private_tags_removed_on_clean: number;
  private_tag_removal_ci_95: [number, number];
  structural_integrity_passed: number;
  structural_integrity_ci_95: [number, number];
  multi_image_patients_checked: number;
  multi_image_patients_consistent: number;
  elapsed_seconds_total: number;
  cases_per_minute_cpu: number;
  ocr_engine_mode: string;
}

export interface BenchmarkLatestResponse {
  executed: boolean;
  banner: string;
  report?: {
    profile: string;
    seed: number;
    hardware: string;
    pseudo_phi_total_files: number;
    pseudo_phi_sample_modalities: Record<string, number>;
    metadata: MetadataBenchmarkRow[];
    stage5_3d_rejected: number;
    stage5_3d_total: number;
    pixel_1000_span: PixelBenchmarkData;
    rsna_ctp_executed: boolean;
  };
  risk_verification?: {
    profile: string;
    redaction_padding_px: number;
    hardware: string;
    nih_1000_span: PixelBenchmarkData;
    combined_cxr_2000_spans?: {
      images_evaluated: number;
      total_synthetic_spans: number;
      full_passed_images: number;
      full_quarantined_images: number;
      quarantine_rate_ci_95: [number, number];
      emitted_spans: number;
      emitted_redacted: number;
      emitted_leaked: number;
      emitted_leak_rate_ci_95: [number, number];
      system_emitted_leak_vs_all_spans_ci_95: [number, number];
    };
    liver_us_107_e2e: LiverUsRow[];
  } | null;
  tcia_2d_e2e?: Tcia2dE2eData | null;
}
