"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { VStack } from "@astryxdesign/core/VStack";
import { EvidenceBreakdown, ScoreSummary } from "@/components/EvidenceBreakdown";
import { FeedbackPanel } from "@/components/FeedbackPanel";
import { Clarifications } from "@/components/Clarifications";
import { InterviewQuestions } from "@/components/InterviewQuestions";
import { useAnswers } from "@/lib/answers";
import { SkillGap } from "@/components/SkillGap";
import { SpecialRequirementsPanel } from "@/components/SpecialRequirements";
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

  const ctx = c?.context ?? null;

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
          back={ctx ? { href: `/jobs/${ctx.job_id}#ung-vien`, label: ctx.job_title ?? `Vị trí #${ctx.job_id}` } : { href: `/runs/${id}`, label: `Lượt đánh giá #${id}` }}
          title={candidateLabel(ids[cid], ctx?.candidate_code ?? cid)}
          subtitle={
            ctx ? (
              <>
                Đánh giá cho vị trí <b className="text-navy">{ctx.job_title}</b> · rubric v{ctx.rubric_version}
                {ctx.cv_version ? ` · CV v${ctx.cv_version}` : ""}
                {role === "hr" ? (
                  <Link href={`/candidates/${ctx.pool_candidate_id}`} className="ml-2 text-accent hover:underline">
                    Hồ sơ ứng viên {ctx.candidate_code} →
                  </Link>
                ) : null}
              </>
            ) : (
              <>
                <span className="font-mono">{cid}</span>
                {ids[cid]?.original_filename ? ` · ${cleanFilename(ids[cid]?.original_filename)}` : ""}
              </>
            )
          }
        />
        {!ctx && siblings.length > 1 ? (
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

      {ctx?.stale ? (
        <Banner
          status="warning"
          title="Kết quả này dựa trên CV hoặc rubric cũ"
          description="Kết quả vẫn được giữ để tra cứu. Mở danh sách ứng viên của vị trí và bấm “Đánh giá lại” để có kết quả theo bản mới."
          collapsible={false}
        />
      ) : null}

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
          <Card title="Kết quả đánh giá">
            <ScoreSummary score={c.score} groups={c.competency_groups ?? []} assessments={c.assessments} />
            <p className="text-xs text-muted">Điểm do hệ thống tính từ bằng chứng theo rubric đã khóa. Đây là thông tin tham khảo, HR là người quyết định.</p>
          </Card>
          <Card title="Bằng chứng theo từng tiêu chí">
            <EvidenceBreakdown assessments={c.assessments} />
          </Card>
          {ctx ? <SpecialRequirementsPanel jobId={ctx.job_id} editable={false} compact /> : null}
          <FeedbackPanel evaluationId={cid} inactive={ctx ? ["restricted", "archived"].includes(ctx.candidate_status) : false} />
          <SkillGap assessments={c.assessments} score={c.score} />
          <InterviewQuestions runId={id} candidateId={cid} assessments={c.assessments} answers={answers.byKey} onAnswer={answers.update} summary={answers.summary} />
          <Clarifications runId={id} candidateId={cid} answers={answers.byKey} onAnswer={answers.update} />
        </>
      ) : c.parse_status === "parsed" ? (
        <Hint>Chưa có kết quả đánh giá cho ứng viên này.</Hint>
      ) : null}

      <details className="rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
        <summary className="cursor-pointer font-semibold text-navy">Văn bản CV đã ẩn danh và thông tin trích xuất (để đối chiếu trích dẫn)</summary>
        <div className="mt-4">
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
        </div>
      </details>

      {role === "hr" && !ctx ? (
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
