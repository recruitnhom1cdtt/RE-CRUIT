"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { EvidenceBreakdown, ScoreSummary } from "@/components/EvidenceBreakdown";
import { InterviewQuestions } from "@/components/InterviewQuestions";
import { Card, ErrorText } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import { EVIDENCE_LABEL, WARNING_LABEL, type CandidateDetail, type EvidenceType } from "@/lib/types";

export default function CandidatePage() {
  const { id, cid } = useParams<{ id: string; cid: string }>();
  const { role } = useRole();
  const [c, setC] = useState<CandidateDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<CandidateDetail>(`/api/runs/${id}/candidates/${cid}`, role).then(setC).catch((e: ApiError) => setError(e.message));
  }, [id, cid, role]);

  if (!c) return <ErrorText message={error} />;
  const s = c.structured;

  return (
    <div className="space-y-6">
      <div>
        <Link href={`/runs/${id}`} className="text-sm text-muted hover:underline">
          ← Lượt sàng lọc #{id}
        </Link>
        <h1 className="mt-1 font-mono text-2xl font-semibold">{c.candidate_id}</h1>
        <p className="text-sm text-muted">Hồ sơ đã ẩn danh. Đây là dữ liệu AI được phép thấy khi đánh giá.</p>
        {c.parse_warnings.length ? (
          <p className="mt-2 text-sm text-amber-700 dark:text-amber-400">
            Cảnh báo: {c.parse_warnings.map((w) => WARNING_LABEL[w] ?? w).join(" · ")}
          </p>
        ) : null}
      </div>

      {c.score && c.assessments ? (
        <>
          <Card title="Kết quả đánh giá (Agent 3 + Python scoring)">
            <ScoreSummary score={c.score} groups={c.competency_groups ?? []} assessments={c.assessments} />
          </Card>
          <Card title="Đánh giá theo tiêu chí">
            <EvidenceBreakdown assessments={c.assessments} />
          </Card>
          <InterviewQuestions runId={id} candidateId={cid} assessments={c.assessments} />
        </>
      ) : c.parse_status === "parsed" ? (
        <p className="text-sm text-muted">Chưa có kết quả đánh giá cho ứng viên này.</p>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Dữ liệu có cấu trúc (Agent 2)">
          {!s ? (
            <p className="text-sm text-muted">Chưa trích xuất được dữ liệu có cấu trúc.</p>
          ) : (
            <div className="space-y-4 text-sm">
              {s.education.length ? (
                <div>
                  <h3 className="font-medium">Học vấn</h3>
                  <ul className="list-disc pl-5">
                    {s.education.map((e, i) => (
                      <li key={i}>
                        {e.degree_or_major} {e.period ? <span className="text-muted">({e.period})</span> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {s.experience.map((e, i) => (
                <div key={i}>
                  <h3 className="font-medium">
                    {e.title}{" "}
                    <span className="text-xs font-normal text-muted">
                      {EVIDENCE_LABEL[e.kind as EvidenceType] ?? e.kind}
                      {e.period ? ` · ${e.period}` : ""}
                    </span>
                  </h3>
                  <ul className="list-disc pl-5">
                    {e.bullets.map((b, j) => (
                      <li key={j}>{b}</li>
                    ))}
                  </ul>
                </div>
              ))}
              {s.skills.length ? (
                <div>
                  <h3 className="font-medium">Kỹ năng</h3>
                  <p>{s.skills.join(", ")}</p>
                </div>
              ) : null}
              {s.languages.length ? (
                <div>
                  <h3 className="font-medium">Ngoại ngữ</h3>
                  <p>{s.languages.join(", ")}</p>
                </div>
              ) : null}
            </div>
          )}
        </Card>

        <Card title="Văn bản nguồn đã ẩn danh">
          <ol className="space-y-2 text-sm">
            {c.segments.map((seg) => (
              <li key={seg.segment_id} className="flex gap-2">
                <span className="w-16 shrink-0 font-mono text-xs text-muted">
                  {seg.page ? `tr.${seg.page}` : ""} {seg.segment_id}
                </span>
                <span className="whitespace-pre-wrap">{seg.text}</span>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </div>
  );
}
