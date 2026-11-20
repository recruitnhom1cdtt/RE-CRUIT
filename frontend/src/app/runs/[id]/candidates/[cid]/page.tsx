"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { VStack } from "@astryxdesign/core/VStack";
import { EvidenceBreakdown, ScoreSummary } from "@/components/EvidenceBreakdown";
import { DecisionPanel } from "@/components/DecisionPanel";
import { Clarifications } from "@/components/Clarifications";
import { InterviewQuestions, QUESTIONS_ANCHOR } from "@/components/InterviewQuestions";
import { useAnswers } from "@/lib/answers";
import { SkillGap } from "@/components/SkillGap";
import { Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { candidateLabel, cleanFilename, useIdentities } from "@/lib/identity";
import { useRole } from "@/lib/role";
import { EVIDENCE_LABEL, WARNING_LABEL, type CandidateDetail, type EvidenceType, type Run } from "@/lib/types";

export default function CandidatePage() {
  const { id, cid } = useParams<{ id: string; cid: string }>();
  const { role } = useRole();
  const [c, setC] = useState<CandidateDetail | null>(null);
  const [siblings, setSiblings] = useState<string[]>([]);
  const ids = useIdentities(id);
  const answers = useAnswers(id, cid);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();
  const [deleting, setDeleting] = useState(false);
  const deleteCv = async () => {
    setDeleting(true);
    setError(null);
    try {
      await api(`/api/runs/${id}/candidates/${cid}`, role, { method: "DELETE" });
      router.push(`/runs/${id}`);
    } catch (e) {
      setError((e as ApiError).message);
      setDeleting(false);
    }
  };

  useEffect(() => {
    setC(null);
    api<CandidateDetail>(`/api/runs/${id}/candidates/${cid}`, role).then(setC).catch((e: ApiError) => setError(e.message));
  }, [id, cid, role]);

  useEffect(() => {
    api<Run>(`/api/runs/${id}`, role)
      .then((r) => setSiblings(r.candidates.filter((x) => x.parse_status === "parsed").map((x) => x.candidate_id)))
      .catch(() => setSiblings([]));
  }, [id, role]);

  if (!c) return error ? <ErrorText message={error} /> : <Loading />;
  const label = (x: string) => candidateLabel(ids[x], x);
  const s = c.structured;
  const pos = siblings.indexOf(cid);
  const prev = pos > 0 ? siblings[pos - 1] : null;
  const next = pos >= 0 && pos < siblings.length - 1 ? siblings[pos + 1] : null;
  const navLink = "rounded-md border border-border px-3 py-1 text-sm hover:bg-background";

  return (
    <VStack gap={6}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <PageHeader
          back={{ href: `/runs/${id}`, label: `Lượt sàng lọc #${id}` }}
          title={candidateLabel(ids[cid], cid)}
          subtitle={
            <>
              <span className="font-mono">{cid}</span>
              {ids[cid]?.original_filename ? ` · ${cleanFilename(ids[cid]?.original_filename)}` : ""}
              {ids[cid]?.email ? ` · ${ids[cid]?.email}` : ""}
              {ids[cid]?.phone ? ` · ${ids[cid]?.phone}` : ""}
            </>
          }
        />
        {siblings.length > 1 ? (
          <nav className="flex items-center gap-2" aria-label="Chuyển ứng viên">
            {prev ? (
              <Link href={`/runs/${id}/candidates/${prev}`} className={navLink}>
                ← {label(prev)}
              </Link>
            ) : null}
            <span className="text-sm text-muted">
              {pos + 1}/{siblings.length}
            </span>
            {next ? (
              <Link href={`/runs/${id}/candidates/${next}`} className={navLink}>
                {label(next)} →
              </Link>
            ) : null}
          </nav>
        ) : null}
      </div>

      {c.parse_warnings.length ? (
        <Banner
          status="warning"
          title="Cảnh báo khi đọc CV"
          description={c.parse_warnings.map((w) => WARNING_LABEL[w] ?? w).join(" · ")}
          collapsible={false}
        />
      ) : null}

      {c.score && c.assessments ? (
        <>
          <Card
            title="Kết quả đánh giá"
            actions={
              <a href={`#${QUESTIONS_ANCHOR}`} className="text-sm text-accent hover:underline">
                Xem câu hỏi phỏng vấn gợi ý ↓
              </a>
            }
          >
            <ScoreSummary score={c.score} groups={c.competency_groups ?? []} assessments={c.assessments} />
          </Card>
          <SkillGap assessments={c.assessments} score={c.score} />
          <InterviewQuestions runId={id} candidateId={cid} assessments={c.assessments} answers={answers.byKey} onAnswer={answers.update} summary={answers.summary} />
          <Clarifications runId={id} candidateId={cid} answers={answers.byKey} onAnswer={answers.update} />
          <DecisionPanel runId={id} candidateId={cid} />
          <Card title="Đánh giá theo từng tiêu chí">
            <EvidenceBreakdown assessments={c.assessments} />
          </Card>
        </>
      ) : c.parse_status === "parsed" ? (
        <Hint>Chưa có kết quả đánh giá cho ứng viên này.</Hint>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Thông tin trích xuất từ CV">
          {!s ? (
            <Hint>Chưa có thông tin có cấu trúc cho CV này.</Hint>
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

        <Card title="Văn bản CV đã ẩn danh">
          <ol className="space-y-2 text-sm">
            {c.segments.map((seg) => (
              <li key={seg.segment_id} className="flex gap-2">
                <span className="w-20 shrink-0 font-mono text-xs text-muted">
                  {seg.page ? `Tr. ${seg.page} · ` : ""}
                  {seg.segment_id}
                </span>
                <span className="whitespace-pre-wrap">{seg.text}</span>
              </li>
            ))}
          </ol>
        </Card>
      </div>

      {role === "hr" ? (
        <div className="flex justify-end">
          <ConfirmButton
            variant="ghost"
            actionVariant="destructive"
            confirmTitle="Xóa CV của ứng viên này?"
            confirmText="Xóa vĩnh viễn file CV, thông tin cá nhân, kết quả chấm, câu hỏi phỏng vấn và quyết định của ứng viên này trong lượt sàng lọc. Các ứng viên khác giữ nguyên. Không thể hoàn tác."
            confirmLabel="Xóa vĩnh viễn"
            loading={deleting}
            onConfirm={deleteCv}
          >
            Xóa CV này
          </ConfirmButton>
        </div>
      ) : null}
    </VStack>
  );
}
