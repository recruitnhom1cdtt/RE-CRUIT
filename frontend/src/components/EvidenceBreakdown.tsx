"use client";

import { useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import {
  PRIORITY_LABEL,
  REQ_STATUS_BADGE,
  REQ_STATUS_HINT,
  REQ_STATUS_LABEL,
  type Assessment,
  type CandidateScore,
  type EvidenceItem,
  type RequirementStatus,
} from "@/lib/types";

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

/** Evidence the validator kept: quote found in the CV and not judged as non-supporting. */
const accepted = (e: EvidenceItem) => e.quote_exists && e.support_correct !== false;

function EvidenceQuote({ e, rejected }: { e: EvidenceItem; rejected?: boolean }) {
  return (
    <blockquote className={`rounded-md border-l-4 bg-background p-2 ${rejected ? "border-red-300 dark:border-red-800" : "border-border"}`}>
      <p className={`text-sm ${rejected ? "line-through decoration-red-400/60" : ""}`}>“{e.quote}”</p>
      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
        <span className="text-xs text-muted">
          {e.page ? `Trang ${e.page}` : ""} {e.segment_id ? `· đoạn ${e.segment_id}` : ""}
        </span>
        <Check ok={e.quote_exists} label={`Có trong CV (${MATCH_LABEL[e.match_type]})`} />
        <Check ok={e.support_correct} label="Chứng minh được tiêu chí" />
      </div>
      {e.support_reason ? <p className="mt-1 text-xs text-muted">{e.support_reason}</p> : null}
    </blockquote>
  );
}

export function StatusPill({ status }: { status: RequirementStatus }) {
  return (
    <span title={REQ_STATUS_HINT[status]} className="inline-block">
      <Badge variant={REQ_STATUS_BADGE[status]} label={REQ_STATUS_LABEL[status]} />
    </span>
  );
}

export function ScoreSummary({ score, groups, assessments }: { score: CandidateScore; groups: string[]; assessments: Assessment[] }) {
  const flagged = assessments.filter((a) => score.must_have_flags.includes(a.criterion_id));
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-6">
        <div>
          <div className="text-xs text-muted">Điểm tổng (thang 0–100)</div>
          <div className="text-4xl font-semibold tabular-nums">{score.total_score.toFixed(1)}</div>
        </div>
        {flagged.length ? (
          <div className="rounded-md border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200">
            <b>Cờ Must-have ({flagged.length} tiêu chí bắt buộc chưa đủ bằng chứng):</b> {flagged.map((a) => `${a.criterion_id} ${a.name}`).join("; ")}
            <div className="text-xs">Hiển thị riêng, không ảnh hưởng điểm tổng và không tự động loại ứng viên.</div>
          </div>
        ) : (
          <div className="text-sm text-muted">Mọi tiêu chí bắt buộc (Must-have) đều có bằng chứng.</div>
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
      <p className="text-xs text-muted">Điểm do hệ thống tính theo công thức cố định và rubric đã khóa, không do AI tự chấm.</p>
    </div>
  );
}

export function EvidenceBreakdown({ assessments }: { assessments: Assessment[] }) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  const toggle = (id: string) =>
    setOpen((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const allOpen = open.size === assessments.length;
  return (
    <div className="overflow-x-auto">
      <div className="mb-2 flex justify-end">
        <button
          type="button"
          className="text-xs text-accent hover:underline"
          onClick={() => setOpen(allOpen ? new Set() : new Set(assessments.map((a) => a.criterion_id)))}
        >
          {allOpen ? "Thu gọn tất cả" : "Mở tất cả bằng chứng"}
        </button>
      </div>
      <table className="w-full text-sm">
        <thead className="text-left text-muted">
          <tr>
            <th className="py-2 pr-2">Tiêu chí</th>
            <th className="py-2 pr-2">Trạng thái</th>
            <th className="py-2 pr-2 text-right">Tỷ trọng (%)</th>
            <th className="py-2 pr-2 text-right">Điểm đóng góp</th>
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
                {a.downgraded ? <div className="mt-1 text-xs text-amber-700 dark:text-amber-400">Đã bị hạ mức</div> : null}
              </td>
              <td className="py-2 pr-2 text-right tabular-nums">{a.weight_normalized?.toFixed(1)}</td>
              <td className="py-2 pr-2 text-right tabular-nums">{a.contribution.toFixed(1)}</td>
              <td className="py-2">
                <button type="button" className="text-xs text-accent hover:underline" onClick={() => toggle(a.criterion_id)}>
                  {open.has(a.criterion_id) ? "Ẩn" : `${a.evidence.length} trích dẫn · ${a.attempts} lượt đánh giá`}
                </button>
                {open.has(a.criterion_id) ? (
                  <div className="mt-2 space-y-2">
                    {a.rationale ? <p className="text-xs text-muted">Nhận định: {a.rationale}</p> : null}
                    {a.downgrade_reason ? <p className="text-xs text-amber-700 dark:text-amber-400">{a.downgrade_reason}</p> : null}
                    {a.evidence.length === 0 ? <p className="text-xs text-muted">Không có trích dẫn.</p> : null}
                    {a.evidence.filter(accepted).map((e, i) => (
                      <EvidenceQuote key={i} e={e} />
                    ))}
                    {a.evidence.some((e) => !accepted(e)) ? (
                      <details className="rounded-md border border-dashed border-border p-2">
                        <summary className="cursor-pointer text-xs text-muted">
                          {a.evidence.filter((e) => !accepted(e)).length} trích dẫn bị hệ thống loại (không có nguyên văn trong CV hoặc không chứng
                          minh được tiêu chí), không dùng để chấm điểm
                        </summary>
                        <div className="mt-2 space-y-2 opacity-70">
                          {a.evidence.filter((e) => !accepted(e)).map((e, i) => (
                            <EvidenceQuote key={i} e={e} rejected />
                          ))}
                        </div>
                      </details>
                    ) : null}
                  </div>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-muted">
        “Không tìm thấy bằng chứng” và “Chưa đủ thông tin” đều đóng góp 0 điểm nhưng mang nghĩa khác nhau. Cả hai chỉ phản ánh nội dung CV, không
        khẳng định ứng viên thiếu năng lực.
      </p>
    </div>
  );
}
