"use client";

import { useState } from "react";
import {
  PRIORITY_LABEL,
  REQ_STATUS_HINT,
  REQ_STATUS_LABEL,
  type Assessment,
  type CandidateScore,
  type EvidenceItem,
  type RequirementStatus,
} from "@/lib/types";

const STATUS_STYLE: Record<RequirementStatus, string> = {
  supported: "bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-200",
  partial: "bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-200",
  missing: "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
  insufficient_information: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200",
};

const MATCH_LABEL: Record<EvidenceItem["match_type"], string> = {
  exact: "khớp nguyên văn",
  normalized: "khớp sau chuẩn hóa",
  fuzzy_located: "định vị gần đúng",
  not_found: "không tìm thấy",
};

function Check({ ok, label }: { ok: boolean | null; label: string }) {
  const style = ok === null ? "text-muted" : ok ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400";
  return (
    <span className={`text-xs ${style}`}>
      {ok === null ? "○" : ok ? "✓" : "✗"} {label}
    </span>
  );
}

export function StatusPill({ status }: { status: RequirementStatus }) {
  return (
    <span title={REQ_STATUS_HINT[status]} className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[status]}`}>
      {REQ_STATUS_LABEL[status]}
    </span>
  );
}

export function ScoreSummary({ score, groups, assessments }: { score: CandidateScore; groups: string[]; assessments: Assessment[] }) {
  const flagged = assessments.filter((a) => score.must_have_flags.includes(a.criterion_id));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-6">
        <div>
          <div className="text-xs text-muted">Điểm tổng (Python, thang 0–100)</div>
          <div className="text-4xl font-semibold tabular-nums">{score.total_score.toFixed(1)}</div>
        </div>
        {flagged.length ? (
          <div className="rounded-md border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200">
            <b>Cờ Must-have ({flagged.length}):</b> {flagged.map((a) => `${a.criterion_id} ${a.name}`).join("; ")}
            <div className="text-xs">Hiển thị riêng, độc lập với điểm tổng. Không tự động loại ứng viên.</div>
          </div>
        ) : (
          <div className="text-sm text-muted">Không có tiêu chí Must-have nào thiếu bằng chứng.</div>
        )}
      </div>
      <table className="w-full max-w-xl text-sm">
        <thead className="text-left text-muted">
          <tr>
            <th className="py-1 pr-2">Nhóm năng lực</th>
            <th className="py-1 text-right">Điểm nhóm</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g} className="border-t border-border">
              <td className="py-1 pr-2">{g}</td>
              <td className="py-1 text-right tabular-nums">{(score.group_scores[g] ?? 0).toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EvidenceBreakdown({ assessments }: { assessments: Assessment[] }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-muted">
          <tr>
            <th className="py-2 pr-2">Tiêu chí</th>
            <th className="py-2 pr-2">Trạng thái</th>
            <th className="py-2 pr-2 text-right">Trọng số</th>
            <th className="py-2 pr-2 text-right">Đóng góp</th>
            <th className="py-2">Bằng chứng</th>
          </tr>
        </thead>
        <tbody>
          {assessments.map((a) => (
            <tr key={a.criterion_id} className="border-t border-border align-top">
              <td className="py-2 pr-2">
                <div className="font-medium">
                  <span className="mr-1 text-xs text-muted">{a.criterion_id}</span>
                  {a.name}
                </div>
                <div className="text-xs text-muted">
                  {a.priority ? PRIORITY_LABEL[a.priority] : ""} · {a.competency_group}
                </div>
              </td>
              <td className="py-2 pr-2">
                <StatusPill status={a.status} />
                {a.downgraded ? <div className="mt-1 text-xs text-amber-700 dark:text-amber-400">Đã hạ trạng thái</div> : null}
              </td>
              <td className="py-2 pr-2 text-right tabular-nums">{a.weight_normalized?.toFixed(1)}</td>
              <td className="py-2 pr-2 text-right tabular-nums">{a.contribution.toFixed(1)}</td>
              <td className="py-2">
                <button type="button" className="text-xs text-accent hover:underline" onClick={() => setOpen(open === a.criterion_id ? null : a.criterion_id)}>
                  {open === a.criterion_id ? "Ẩn" : `${a.evidence.length} trích dẫn · ${a.attempts} lượt đánh giá`}
                </button>
                {open === a.criterion_id ? (
                  <div className="mt-2 space-y-2">
                    {a.rationale ? <p className="text-xs text-muted">Nhận định: {a.rationale}</p> : null}
                    {a.downgrade_reason ? <p className="text-xs text-amber-700 dark:text-amber-400">{a.downgrade_reason}</p> : null}
                    {a.evidence.length === 0 ? <p className="text-xs text-muted">Không có trích dẫn.</p> : null}
                    {a.evidence.map((e, i) => (
                      <blockquote key={i} className="rounded-md border-l-4 border-border bg-background p-2">
                        <p className="text-sm">“{e.quote}”</p>
                        <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
                          <span className="text-xs text-muted">{e.page ? `Trang ${e.page}` : ""} {e.segment_id ? `· ${e.segment_id}` : ""}</span>
                          <Check ok={e.quote_exists} label={`Tồn tại trong CV (${MATCH_LABEL[e.match_type]})`} />
                          <Check ok={e.support_correct} label="Hỗ trợ tiêu chí" />
                        </div>
                        {e.support_reason ? <p className="mt-1 text-xs text-muted">{e.support_reason}</p> : null}
                      </blockquote>
                    ))}
                  </div>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-muted">
        “Không tìm thấy bằng chứng” và “Chưa đủ thông tin” đều đóng góp 0% điểm nhưng mang nghĩa khác nhau. Cả hai chỉ phản ánh nội dung CV, không khẳng định ứng viên không có năng lực.
      </p>
    </div>
  );
}
