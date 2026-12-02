"use client";

import { useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { AgentActivity } from "@/components/AgentActivity";
import { Button, Card, ConfirmButton, ErrorText, Hint, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import { LEVEL_LABEL, type JobDetail } from "@/lib/types";

const NOTE_LABEL: Record<string, string> = {
  added_missing_must_have: "Agent bổ sung lại yêu cầu bắt buộc của Hiring Manager mà bản nháp còn thiếu",
  lowered_ai_must_have: "Agent tự đề xuất yêu cầu này nên chỉ để ở mức mong muốn (không tự thêm yêu cầu bắt buộc)",
  removed_discriminatory: "Đã bỏ khỏi JD vì có thể mang tính phân biệt đối xử",
  request_discriminatory: "Yêu cầu tuyển dụng có nội dung có thể vi phạm quy định chống phân biệt đối xử (Bộ luật Lao động 2019, Điều 8); không đưa vào JD",
};
const PRIORITY_LABEL = { must_have: "Bắt buộc", should_have: "Mong muốn", nice_to_have: "Điểm cộng" } as const;

/** JD tab: the hiring request, what the JD agent did, the JD text (editable by HR until the rubric is locked). */
export function JDPanel({ job, locked, onChanged }: { job: JobDetail; locked: boolean; onChanged: () => void }) {
  const { role } = useRole();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(job.raw_text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const req = job.requisition;
  const draft = job.jd_draft;

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/jobs/${job.id}/text`, role, { method: "PUT", body: JSON.stringify({ raw_text: text }) });
      setEditing(false);
      onChanged();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {req ? (
        <Card title="Yêu cầu tuyển dụng (đầu vào của JD Agent)">
          <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[10rem_1fr]">
            <dt className="text-muted">Vị trí</dt>
            <dd>{req.title}</dd>
            <dt className="text-muted">Cấp bậc · số lượng</dt>
            <dd>
              {LEVEL_LABEL[req.level]} · {req.headcount} người
            </dd>
            {req.department ? (
              <>
                <dt className="text-muted">Bộ phận</dt>
                <dd>{req.department}</dd>
              </>
            ) : null}
            {req.reason ? (
              <>
                <dt className="text-muted">Lý do tuyển</dt>
                <dd>{req.reason}</dd>
              </>
            ) : null}
            <dt className="text-muted">Yêu cầu bắt buộc</dt>
            <dd className="whitespace-pre-wrap">{req.must_have}</dd>
            {req.nice_to_have ? (
              <>
                <dt className="text-muted">Yêu cầu mong muốn</dt>
                <dd className="whitespace-pre-wrap">{req.nice_to_have}</dd>
              </>
            ) : null}
          </dl>
        </Card>
      ) : null}

      {draft ? (
        <Card title="JD Agent đã làm gì">
          <Hint>
            Agent soạn JD sau {draft.rounds} vòng tự kiểm tra. Mỗi yêu cầu bên dưới ghi rõ nguồn: từ yêu cầu tuyển dụng hay do agent đề xuất.
            HR và Hiring Manager cần đọc các điểm này trước khi duyệt.
          </Hint>
          {draft.notes.length ? (
            <ul className="space-y-1 text-sm">
              {draft.notes.map((n, i) => (
                <li key={i} className="border-l-2 border-amber pl-2">
                  <span className="font-medium">{n.text}</span> – {NOTE_LABEL[n.type] ?? n.type}
                </li>
              ))}
            </ul>
          ) : null}
          <ul className="space-y-1 text-sm">
            {draft.requirements.map((r, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2">
                <Badge variant={r.priority === "must_have" ? "error" : r.priority === "should_have" ? "warning" : "neutral"} label={PRIORITY_LABEL[r.priority]} />
                <span>{r.text}</span>
                {!r.from_request ? <Badge variant="info" label="Agent đề xuất" /> : null}
              </li>
            ))}
          </ul>
          {draft.open_questions.length ? (
            <div className="rounded-md border border-blue-300 bg-blue-50 p-3 text-sm dark:border-blue-800 dark:bg-blue-950/40">
              <p className="font-medium">Câu hỏi agent cần Hiring Manager làm rõ</p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {draft.open_questions.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </Card>
      ) : null}

      <Card
        title={job.origin === "jd_agent" ? "Nội dung JD do agent soạn" : "Nội dung JD đã trích xuất"}
        actions={
          role === "hr" && !locked && !editing ? (
            <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
              Sửa JD
            </Button>
          ) : null
        }
      >
        {locked ? <Hint>Rubric của vị trí đã khóa nên JD không sửa được nữa (tiêu chí phải khớp với JD đã duyệt).</Hint> : null}
        {editing ? (
          <>
            <textarea className={`${inputClass} min-h-[24rem] font-sans`} value={text} onChange={(e) => setText(e.target.value)} />
            <ErrorText message={error} />
            <div className="flex flex-wrap gap-2">
              <ConfirmButton
                loading={busy}
                confirmTitle="Lưu JD và phân tích lại?"
                confirmText="Sau khi lưu, agent phân tích lại JD và tạo phiên bản rubric mới để rubric khớp với JD (tốn khoảng 2–3 lượt gọi Gemini)."
                confirmLabel="Lưu và phân tích lại"
                onConfirm={save}
              >
                Lưu và phân tích lại
              </ConfirmButton>
              <Button variant="ghost" onClick={() => { setEditing(false); setText(job.raw_text); }}>
                Hủy
              </Button>
            </div>
          </>
        ) : (
          <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap font-sans text-sm leading-relaxed">{job.raw_text}</pre>
        )}
      </Card>

      <AgentActivity jobId={job.id} />
    </div>
  );
}
