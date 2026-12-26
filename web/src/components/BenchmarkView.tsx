import { AlertTriangle, CheckCircle2 } from "lucide-react";
import type { BenchmarkLatestResponse } from "../types";

interface BenchmarkViewProps {
  benchmark: BenchmarkLatestResponse | null;
}

function fmtPct(v: number): string {
  return `${(v * 100).toFixed(2)}%`;
}

export function BenchmarkView({ benchmark }: BenchmarkViewProps) {
  if (!benchmark?.executed || !benchmark.report) {
    return (
      <div className="nw-card-parchment rounded-2xl p-10 text-center text-sm text-[#4A5D54]">
        No QA verification report found at{" "}
        <code className="font-mono-tech text-[#141C18]">
          data/output/benchmarks/latest_report.json
        </code>
        . Run{" "}
        <code className="font-mono-tech text-[#143D2B]">
          python -m benchmarks.run_full_benchmark
        </code>
        .
      </div>
    );
  }

  const { report, risk_verification: risk } = benchmark;
  const mont = report.pixel_1000_span;
  const nih = risk?.nih_1000_span;
  const pooled = risk?.combined_cxr_2000_spans;
  const tcia = benchmark.tcia_2d_e2e;

  return (
    <div className="space-y-6">
      <header className="fg-enter border-b border-[#E2DACB] pb-6 space-y-1.5">
        <div className="inline-flex items-center gap-2 rounded-full border border-[#C89B3C]/45 bg-[#C89B3C]/12 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#7C5A14]">
          Quality Assurance Ledger · Seed {report.seed}
        </div>
        <h1 className="font-editorial text-4xl font-medium tracking-tight text-[#141C18]">
          System Verification &amp; 95% CI Report
        </h1>
        <p className="text-xs font-mono-tech text-[#4A5D54]">{report.hardware}</p>
      </header>

      <div className="fg-enter-d1 rounded-xl border border-[#C89B3C]/45 bg-[#C89B3C]/12 px-4 py-3 text-xs text-[#141C18] flex items-center gap-2.5">
        <AlertTriangle className="h-4 w-4 text-[#7C5A14] shrink-0" />
        <span>
          <strong>RSNA CTP not executed</strong> — only systems actually run in this repository are
          shown below. Zero real patient PHI.
        </span>
      </div>

      {/* Part A */}
      <section className="fg-enter-d1 nw-card rounded-2xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
            Metadata &amp; Private Tags (n={report.pseudo_phi_total_files} TCIA DICOMs)
          </h2>
          <span className="rounded-full bg-[#143D2B]/10 border border-[#143D2B]/25 px-3 py-1 text-[11px] font-mono-tech font-semibold text-[#143D2B]">
            3D Gate: {report.stage5_3d_rejected}/{report.stage5_3d_total} blocked
          </span>
        </div>

        <div className="space-y-3.5">
          {report.metadata.map((row) => {
            const widthPct = Math.max(0.8, row.recall * 100);
            const isFull = row.system === "meddeid_vn_full";
            return (
              <div key={row.system} className="space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span
                    className={`font-mono-tech ${
                      isFull ? "text-[#143D2B] font-bold" : "text-[#141C18]"
                    }`}
                  >
                    {row.system}{" "}
                    <span className="text-[#4A5D54] font-normal">({row.version})</span>
                  </span>
                  <span className="font-mono-tech text-[#4A5D54]">
                    {row.all_removed.toLocaleString()}/{row.all_total.toLocaleString()} (
                    {(row.recall * 100).toFixed(1)}%) · 95% CI [{fmtPct(row.ci_95[0])},{" "}
                    {fmtPct(row.ci_95[1])}]
                  </span>
                </div>
                <div className="h-2.5 rounded-full bg-[#F2ECE1] overflow-hidden border border-[#E2DACB]">
                  <div
                    className={`h-full rounded-full ${
                      isFull
                        ? "bg-[#143D2B]"
                        : row.recall > 0.9
                          ? "bg-[#1E563D]/70"
                          : "bg-[#9E1B32]/75"
                    }`}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Part B */}
      <section className="fg-enter-d2 nw-card rounded-2xl p-6 space-y-4 overflow-x-auto">
        <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
          Vietnamese Pixel Burn-In (v3 Border-Strip Stacked Canvas)
        </h2>
        <table className="w-full text-left text-xs min-w-[680px]">
          <thead className="border-b border-[#E2DACB] text-[#4A5D54] uppercase text-[10px] tracking-wider">
            <tr>
              <th className="py-2.5 pr-4">Cohort</th>
              <th className="py-2.5 pr-4">Passed / Quar.</th>
              <th className="py-2.5 pr-4">Emitted Recall</th>
              <th className="py-2.5 pr-4">System Leak vs All Spans (95% CI)</th>
              <th className="py-2.5 pr-4">No-2nd-Pass</th>
              <th className="py-2.5">CPU Rate</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2DACB]/80 font-mono-tech text-[11px]">
            <tr>
              <td className="py-3 pr-4 text-[#141C18] font-medium">Montgomery (n=1,000)</td>
              <td className="py-3 pr-4">
                {mont.full_passed_images}/{mont.full_quarantined_images}
              </td>
              <td className="py-3 pr-4">
                {mont.emitted_redacted}/{mont.emitted_spans}
              </td>
              <td className="py-3 pr-4 text-[#143D2B] font-semibold">
                {mont.emitted_leaked}/1,000 [{fmtPct(mont.system_emitted_leak_vs_all_spans_ci_95[0])}
                , {fmtPct(mont.system_emitted_leak_vs_all_spans_ci_95[1])}]
              </td>
              <td className="py-3 pr-4 text-[#9E1B32]">
                {mont.ablation_no_second_pass.emitted_leaked}/
                {mont.ablation_no_second_pass.emitted_spans}
              </td>
              <td className="py-3">{mont.cases_per_minute_cpu_single_pass_est.toFixed(1)}/min</td>
            </tr>
            {nih && (
              <tr>
                <td className="py-3 pr-4 text-[#141C18] font-medium">NIH images_001 (n=1,000)</td>
                <td className="py-3 pr-4">
                  {nih.full_passed_images}/{nih.full_quarantined_images}
                </td>
                <td className="py-3 pr-4">
                  {nih.emitted_redacted}/{nih.emitted_spans}
                </td>
                <td className="py-3 pr-4 text-[#143D2B] font-semibold">
                  {nih.emitted_leaked}/1,000 [{fmtPct(nih.system_emitted_leak_vs_all_spans_ci_95[0])}
                  , {fmtPct(nih.system_emitted_leak_vs_all_spans_ci_95[1])}]
                </td>
                <td className="py-3 pr-4 text-[#9E1B32]">
                  {nih.ablation_no_second_pass.emitted_leaked}/
                  {nih.ablation_no_second_pass.emitted_spans}
                </td>
                <td className="py-3">{nih.cases_per_minute_cpu_single_pass_est.toFixed(1)}/min</td>
              </tr>
            )}
            {pooled && (
              <tr className="bg-[#143D2B]/5">
                <td className="py-3 pr-4 text-[#143D2B] font-bold">Pooled CXR (n=2,000)*</td>
                <td className="py-3 pr-4">
                  {pooled.full_passed_images}/{pooled.full_quarantined_images}
                </td>
                <td className="py-3 pr-4">
                  {pooled.emitted_redacted}/{pooled.emitted_spans}
                </td>
                <td className="py-3 pr-4 text-[#143D2B] font-bold">
                  {pooled.emitted_leaked}/2,000 [
                  {fmtPct(pooled.system_emitted_leak_vs_all_spans_ci_95[0])},{" "}
                  {fmtPct(pooled.system_emitted_leak_vs_all_spans_ci_95[1])}]
                </td>
                <td className="py-3 pr-4 text-[#4A5D54]">—</td>
                <td className="py-3 text-[#4A5D54]">—</td>
              </tr>
            )}
          </tbody>
        </table>
        {pooled && (
          <p className="text-xs text-[#4A5D54]">
            *Conditional emitted-only leak rate: {pooled.emitted_leaked}/{pooled.emitted_spans}{" "}
            (95% CI [{fmtPct(pooled.emitted_leak_rate_ci_95[0])},{" "}
            {fmtPct(pooled.emitted_leak_rate_ci_95[1])}]). All 3 remaining leaks are top-right marker
            collisions. Central lung hits on passed Montgomery cases:{" "}
            <strong className="font-mono-tech text-[#143D2B]">
              {mont.central_lung_hits_on_passed ?? 0}/{mont.full_passed_images}
            </strong>
            .
          </p>
        )}
      </section>

      {/* Part C */}
      {risk?.liver_us_107_e2e && risk.liver_us_107_e2e.length > 0 && (
        <section className="fg-enter-d3 nw-card rounded-2xl p-6 space-y-3 overflow-x-auto">
          <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
            Real Multi-Frame Ultrasound E2E (LiverUS-107, GE Healthcare)
          </h2>
          <table className="w-full text-left text-xs min-w-[680px]">
            <thead className="border-b border-[#E2DACB] text-[#4A5D54] uppercase text-[10px] tracking-wider">
              <tr>
                <th className="py-2.5 pr-4">Series File</th>
                <th className="py-2.5 pr-4">Frames</th>
                <th className="py-2.5 pr-4">Private Removed</th>
                <th className="py-2.5 pr-4">(0018,6011) ROIs</th>
                <th className="py-2.5 pr-4">TS &amp; Photo</th>
                <th className="py-2.5 pr-4">Decision</th>
                <th className="py-2.5">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2DACB]/80 font-mono-tech text-[11px]">
              {risk.liver_us_107_e2e.map((us) => (
                <tr key={us.filename}>
                  <td className="py-3 pr-4 text-[#141C18]">{us.filename.slice(0, 14)}…dcm</td>
                  <td className="py-3 pr-4">{us.num_frames}</td>
                  <td className="py-3 pr-4">
                    {us.private_tags_removed}/{us.private_tags_before}
                  </td>
                  <td className="py-3 pr-4">
                    {us.us_roi_count_after}/{us.us_roi_count_before}{" "}
                    {us.us_rois_preserved ? "✓" : "✗"}
                  </td>
                  <td className="py-3 pr-4">
                    {us.photometric_interpretation} (
                    {us.transfer_syntax_preserved && us.photometric_preserved
                      ? "intact"
                      : "changed"}
                    )
                  </td>
                  <td className="py-3 pr-4">
                    <span className="inline-flex items-center gap-1 text-[#143D2B] font-semibold">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {us.status}
                    </span>
                  </td>
                  <td className="py-3">{us.elapsed_seconds.toFixed(1)}s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {/* Part D */}
      {tcia && (
        <section className="fg-enter-d3 nw-card rounded-2xl p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-editorial text-2xl font-medium text-[#141C18]">
              Real Multi-Vendor 2D E2E (Pseudo-PHI-DICOM-Data, n={tcia.files_evaluated})
            </h2>
            <span className="rounded-full bg-[#C89B3C]/15 border border-[#C89B3C]/40 px-3 py-1 text-[11px] font-mono-tech text-[#7C5A14]">
              Reported separately from synthetic burn-in
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3.5 space-y-1">
              <div className="text-[10px] uppercase tracking-wider text-[#4A5D54]">CLEAN Rate</div>
              <div className="font-mono-tech text-base font-bold text-[#143D2B]">
                {tcia.clean_count}/{tcia.files_evaluated} (
                {((tcia.clean_count / Math.max(1, tcia.files_evaluated)) * 100).toFixed(1)}%)
              </div>
              <div className="font-mono-tech text-[11px] text-[#4A5D54]">
                95% CI [{fmtPct(tcia.clean_rate_ci_95[0])}, {fmtPct(tcia.clean_rate_ci_95[1])}]
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3.5 space-y-1">
              <div className="text-[10px] uppercase tracking-wider text-[#4A5D54]">Quarantine</div>
              <div className="font-mono-tech text-base font-bold text-[#7C5A14]">
                {tcia.quarantined_count}/{tcia.files_evaluated} (
                {((tcia.quarantined_count / Math.max(1, tcia.files_evaluated)) * 100).toFixed(1)}%)
              </div>
              <div className="font-mono-tech text-[11px] text-[#4A5D54]">
                95% CI [{fmtPct(tcia.quarantine_rate_ci_95[0])},{" "}
                {fmtPct(tcia.quarantine_rate_ci_95[1])}]
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3.5 space-y-1">
              <div className="text-[10px] uppercase tracking-wider text-[#4A5D54]">
                Private Tags (CLEAN)
              </div>
              <div className="font-mono-tech text-base font-bold text-[#143D2B]">
                {tcia.private_tags_removed_on_clean}/{tcia.private_tags_before_on_clean}
              </div>
              <div className="font-mono-tech text-[11px] text-[#4A5D54]">
                95% CI [{fmtPct(tcia.private_tag_removal_ci_95[0])},{" "}
                {fmtPct(tcia.private_tag_removal_ci_95[1])}]
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF7F2] border border-[#E2DACB] p-3.5 space-y-1">
              <div className="text-[10px] uppercase tracking-wider text-[#4A5D54]">
                Integrity &amp; Linkage
              </div>
              <div className="font-mono-tech text-base font-bold text-[#143D2B]">
                {tcia.structural_integrity_passed}/{tcia.clean_count} intact
              </div>
              <div className="font-mono-tech text-[11px] text-[#4A5D54]">
                95% CI [{fmtPct(tcia.structural_integrity_ci_95[0])},{" "}
                {fmtPct(tcia.structural_integrity_ci_95[1])}] · HMAC{" "}
                {tcia.multi_image_patients_consistent}/{tcia.multi_image_patients_checked}
              </div>
            </div>
          </div>
          <p className="text-[11px] font-mono-tech text-[#4A5D54]">
            Modalities:{" "}
            {Object.entries(tcia.modalities)
              .map(([k, v]) => `${k}=${v} (clean ${tcia.clean_by_modality[k] ?? 0})`)
              .join(" · ")}{" "}
            · Throughput: {tcia.cases_per_minute_cpu.toFixed(2)} cases/min CPU (
            {tcia.elapsed_seconds_total.toFixed(1)}s)
          </p>
        </section>
      )}
    </div>
  );
}
