export type NavTab = "studio" | "quarantine";

export interface HealthResponse {
  status: string;
  profile_version: string;
  ttl_seconds: number;
  persistence_mode?: "memory" | "postgres";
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
