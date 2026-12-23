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
      <div className="rounded-xl border border-slate-800 bg-[#0d1424] p-8 text-center text-sm text-slate-400">
        No benchmark JSON report found at{" "}
        <code className="font-mono-tech text-slate-200">
          data/output/benchmarks/latest_report.json
        </code>
        . Run <code className="font-mono-tech text-cyan-300">python -m benchmarks.run_full_benchmark</code>.
      </div>
    );
  }

  const { report, risk_verification: risk } = benchmark;
  const mont = report.pixel_1000_span;
  const nih = risk?.nih_1000_span;
  const pooled = risk?.combined_cxr_2000_spans;

  return (
    <div className="space-y-6">
      <header className="border-b border-slate-800/80 pb-5">
        <p className="text-xs uppercase tracking-[0.18em] text-cyan-400 font-mono-tech mb-1">
          Observed Local Results · Seed {report.seed}
        </p>
        <h2 className="text-2xl font-semibold tracking-tight text-white">
          Benchmark &amp; Clopper-Pearson 95% CI Report
        </h2>
        <p className="text-xs text-slate-400 mt-1 font-mono-tech">{report.hardware}</p>
      </header>

      {/* RSNA CTP Honesty Note */}
      <div className="rounded-lg border border-slate-800 bg-[#0d1424] px-4 py-2.5 text-xs text-slate-300 flex items-center gap-2">
        <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0" />
        <span>
          <strong>RSNA CTP not executed</strong> — only systems actually run in this repository are
          shown below. Zero real patient PHI.
        </span>
      </div>

      {/* Part A: Metadata & Private Tags */}
      <section className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">
            Part A — Metadata &amp; Private Tags (Pseudo-PHI-DICOM-Data, n={report.pseudo_phi_total_files} files)
          </h3>
          <span className="text-[11px] font-mono-tech text-emerald-300">
            Stage 5 3D Gate: {report.stage5_3d_rejected}/{report.stage5_3d_total} blocked
          </span>
        </div>

        <div className="space-y-3">
          {report.metadata.map((row) => {
            const widthPct = Math.max(0.5, row.recall * 100);
            const isFull = row.system === "meddeid_vn_full";
            return (
              <div key={row.system} className="space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className={`font-mono-tech ${isFull ? "text-cyan-300 font-semibold" : "text-slate-200"}`}>
                    {row.system}{" "}
                    <span className="text-slate-500 font-normal">({row.version})</span>
                  </span>
                  <span className="font-mono-tech text-slate-300">
                    {row.all_removed.toLocaleString()}/{row.all_total.toLocaleString()} ({(row.recall * 100).toFixed(1)}%) · 95% CI [{fmtPct(row.ci_95[0])}, {fmtPct(row.ci_95[1])}]
                  </span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-900 overflow-hidden border border-slate-800">
                  <div
                    className={`h-full rounded-full ${isFull ? "bg-cyan-400" : row.recall > 0.9 ? "bg-emerald-500/80" : "bg-amber-500/75"}`}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Part B: Pixel Burn-In */}
      <section className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-5 space-y-4 overflow-x-auto">
        <h3 className="text-sm font-semibold text-white">
          Part B — Vietnamese Pixel Burn-In (v3 Border-Strip Stacked Canvas)
        </h3>
        <table className="w-full text-left text-xs min-w-[680px]">
          <thead className="border-b border-slate-800 text-slate-400 uppercase text-[10px] tracking-wider">
            <tr>
              <th className="py-2 pr-4">Cohort</th>
              <th className="py-2 pr-4">Passed / Quar.</th>
              <th className="py-2 pr-4">Emitted Recall</th>
              <th className="py-2 pr-4">System Leak vs All Spans (95% CI)</th>
              <th className="py-2 pr-4">No-2nd-Pass Leak</th>
              <th className="py-2">CPU Rate</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60 font-mono-tech text-[11px]">
            <tr>
              <td className="py-2.5 pr-4 text-slate-200">Montgomery (n=1,000)</td>
              <td className="py-2.5 pr-4">{mont.full_passed_images}/{mont.full_quarantined_images}</td>
              <td className="py-2.5 pr-4">{mont.emitted_redacted}/{mont.emitted_spans}</td>
              <td className="py-2.5 pr-4 text-emerald-300">
                {mont.emitted_leaked}/1,000 [{fmtPct(mont.system_emitted_leak_vs_all_spans_ci_95[0])}, {fmtPct(mont.system_emitted_leak_vs_all_spans_ci_95[1])}]
              </td>
              <td className="py-2.5 pr-4 text-amber-300">
                {mont.ablation_no_second_pass.emitted_leaked}/{mont.ablation_no_second_pass.emitted_spans}
              </td>
              <td className="py-2.5">{mont.cases_per_minute_cpu_single_pass_est.toFixed(1)}/min</td>
            </tr>
            {nih && (
              <tr>
                <td className="py-2.5 pr-4 text-slate-200">NIH images_001 (n=1,000)</td>
                <td className="py-2.5 pr-4">{nih.full_passed_images}/{nih.full_quarantined_images}</td>
                <td className="py-2.5 pr-4">{nih.emitted_redacted}/{nih.emitted_spans}</td>
                <td className="py-2.5 pr-4 text-emerald-300">
                  {nih.emitted_leaked}/1,000 [{fmtPct(nih.system_emitted_leak_vs_all_spans_ci_95[0])}, {fmtPct(nih.system_emitted_leak_vs_all_spans_ci_95[1])}]
                </td>
                <td className="py-2.5 pr-4 text-amber-300">
                  {nih.ablation_no_second_pass.emitted_leaked}/{nih.ablation_no_second_pass.emitted_spans}
                </td>
                <td className="py-2.5">{nih.cases_per_minute_cpu_single_pass_est.toFixed(1)}/min</td>
              </tr>
            )}
            {pooled && (
              <tr className="bg-cyan-500/5">
                <td className="py-2.5 pr-4 text-cyan-300 font-semibold">Pooled CXR (n=2,000)*</td>
                <td className="py-2.5 pr-4">{pooled.full_passed_images}/{pooled.full_quarantined_images}</td>
                <td className="py-2.5 pr-4">{pooled.emitted_redacted}/{pooled.emitted_spans}</td>
                <td className="py-2.5 pr-4 text-emerald-300 font-semibold">
                  {pooled.emitted_leaked}/2,000 [{fmtPct(pooled.system_emitted_leak_vs_all_spans_ci_95[0])}, {fmtPct(pooled.system_emitted_leak_vs_all_spans_ci_95[1])}]
                </td>
                <td className="py-2.5 pr-4 text-slate-400">—</td>
                <td className="py-2.5 text-slate-400">—</td>
              </tr>
            )}
          </tbody>
        </table>
        {pooled && (
          <p className="text-[11px] text-slate-400">
            *Conditional emitted-only leak rate: {pooled.emitted_leaked}/{pooled.emitted_spans} (
            95% CI [{fmtPct(pooled.emitted_leak_rate_ci_95[0])},{" "}
            {fmtPct(pooled.emitted_leak_rate_ci_95[1])}]). All 3 remaining leaks are top-right marker
            collisions. Central lung hits on passed Montgomery cases:{" "}
            <span className="font-mono-tech text-emerald-300">
              {mont.central_lung_hits_on_passed ?? 0}/{mont.full_passed_images}
            </span>
            .
          </p>
        )}
      </section>

      {/* Part C: Real Multi-Frame Ultrasound */}
      {risk?.liver_us_107_e2e && risk.liver_us_107_e2e.length > 0 && (
        <section className="rounded-xl border border-slate-800/80 bg-[#0d1424] p-5 space-y-3 overflow-x-auto">
          <h3 className="text-sm font-semibold text-white">
            Part C — Real Multi-Frame Ultrasound E2E (LiverUS-107, GE Healthcare)
          </h3>
          <table className="w-full text-left text-xs min-w-[680px]">
            <thead className="border-b border-slate-800 text-slate-400 uppercase text-[10px] tracking-wider">
              <tr>
                <th className="py-2 pr-4">Series File</th>
                <th className="py-2 pr-4">Frames</th>
                <th className="py-2 pr-4">Private Removed</th>
                <th className="py-2 pr-4">(0018,6011) ROIs</th>
                <th className="py-2 pr-4">TS &amp; Photo</th>
                <th className="py-2 pr-4">Decision</th>
                <th className="py-2">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono-tech text-[11px]">
              {risk.liver_us_107_e2e.map((us) => (
                <tr key={us.filename}>
                  <td className="py-2.5 pr-4 text-slate-200">{us.filename.slice(0, 14)}…dcm</td>
                  <td className="py-2.5 pr-4">{us.num_frames}</td>
                  <td className="py-2.5 pr-4">{us.private_tags_removed}/{us.private_tags_before}</td>
                  <td className="py-2.5 pr-4">
                    {us.us_roi_count_after}/{us.us_roi_count_before}{" "}
                    {us.us_rois_preserved ? "✓" : "✗"}
                  </td>
                  <td className="py-2.5 pr-4">
                    {us.photometric_interpretation} ({us.transfer_syntax_preserved && us.photometric_preserved ? "intact" : "changed"})
                  </td>
                  <td className="py-2.5 pr-4">
                    <span className="inline-flex items-center gap-1 text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {us.status}
                    </span>
                  </td>
                  <td className="py-2.5">{us.elapsed_seconds.toFixed(1)}s</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
