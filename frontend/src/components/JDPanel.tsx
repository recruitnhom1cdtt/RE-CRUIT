"use client";

import { useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button, Card, ConfirmButton, ErrorText, Hint, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import { useRole } from "@/lib/role";
import { LEVEL_LABEL, type JobDetail } from "@/lib/types";

const NOTE_LABEL: Record<string, string> = {
  added_missing_must_have: "Agent bổ sung lại yêu cầu bắt buộc của Hiring Manager mà bản nháp còn thiếu",
  lowered_ai_must_have: "Agent tự đề xuất yêu cầu này nên chỉ để ở mức mong muốn (không tự thêm yêu cầu bắt buộc)",
  removed_ai_protected: "Đã bỏ: agent tự thêm yêu cầu về thuộc tính cá nhân mà HR không nêu",
  removed_discriminatory: "Đã bỏ khỏi JD (bản cũ)",
  request_discriminatory: "Yêu cầu về thuộc tính cá nhân trong yêu cầu tuyển dụng (bản cũ)",
};
const PRIORITY_LABEL = { must_have: "Bắt buộc", should_have: "Mong muốn", nice_to_have: "Điểm cộng" } as const;

const WHO_LABEL: Record<string, string> = { agent: "Job Creation Agent", hr: "HR", hiring_manager: "Hiring Manager" };

/** Conversation between HR and the Job Creation Agent (each JD change is a new version). */
function AgentChat({ job, onChanged }: { job: JobDetail; onChanged: () => void }) {
  const { role } = useRole();
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const editable = role === "hr" && ["draft", "open", "paused"].includes(job.status);
  const lastQuestions = [...job.conversation].reverse().find((m) => m.role === "agent")?.questions ?? [];

  const send = async (text: string) => {
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/api/jobs/${job.id}/chat`, role, { method: "POST", body: JSON.stringify({ message: text }) });
      setMsg("");
      onChanged();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Trao đổi với Job Creation Agent">
      <Hint>
        Nhắn yêu cầu bằng lời thường, ví dụ “thêm yêu cầu biết SQL ở mức cơ bản” hoặc trả lời câu hỏi của agent. Mỗi lần agent sửa JD là một phiên bản mới
        (mỗi tin nhắn tốn 1 lượt gọi Gemini).
        {job.status !== "draft" ? " Vị trí đã được duyệt: sửa JD sẽ tạo rubric phiên bản mới và phải duyệt lại." : ""}
      </Hint>
      <ol className="max-h-[26rem] space-y-3 overflow-auto rounded-lg bg-background p-3">
        {job.conversation.length === 0 ? <li className="text-sm text-muted">Chưa có trao đổi nào.</li> : null}
        {job.conversation.map((m, i) => (
          <li key={i} className={`flex ${m.role === "hr" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[85%] rounded-xl px-3 py-2 text-sm shadow-sm ${
                m.role === "hr" ? "bg-navy text-white" : m.role === "hiring_manager" ? "bg-orange/10 ring-1 ring-orange/30" : "bg-surface ring-1 ring-border"
              }`}
            >
              <p className={`text-xs font-semibold ${m.role === "hr" ? "text-white/80" : "text-muted"}`}>
                {WHO_LABEL[m.role] ?? m.role}
                {m.jd_version ? ` · JD phiên bản ${m.jd_version}` : ""} · {fmtTime(m.at)}
              </p>
              {/* Explicit colour: the global paragraph style would otherwise paint dark text on the navy bubble. */}
              <p className={`whitespace-pre-wrap ${m.role === "hr" ? "text-white" : "text-foreground"}`}>{m.text}</p>
              {m.questions?.length ? (
                <ul className={`mt-1 list-disc pl-5 ${m.role === "hr" ? "text-white" : ""}`}>
                  {m.questions.map((q, k) => (
                    <li key={k}>{q}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          </li>
        ))}
        {busy ? <li className="text-sm text-muted">Agent đang soạn trả lời…</li> : null}
      </ol>
      {editable ? (
        <div className="space-y-2">
          {lastQuestions.length ? (
            <p className="text-xs text-muted">Gợi ý: trả lời trực tiếp các câu hỏi agent vừa nêu.</p>
          ) : null}
          <textarea
            className={`${inputClass} min-h-[5rem]`}
            placeholder="Nhắn cho agent…"
            value={msg}
            onChange={(e) => setMsg(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send(msg);
            }}
            disabled={busy}
            aria-label="Tin nhắn cho Job Creation Agent"
          />
          <ErrorText message={error} />
          <div className="flex items-center gap-3">
            <Button onClick={() => send(msg)} loading={busy} disabled={!msg.trim()}>
              Gửi cho agent
            </Button>
            <span className="text-xs text-muted">Ctrl + Enter để gửi</span>
          </div>
        </div>
      ) : null}
    </Card>
  );
}

/** JD tab: agent conversation, hiring request, what the agent did, JD versions. */
export function JDPanel({ job, onChanged, onProposed }: { job: JobDetail; onChanged: () => void; onProposed?: () => void }) {
  const { role } = useRole();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(job.raw_text);
  const [busy, setBusy] = useState(false);
  const [proposing, setProposing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shownVersion, setShownVersion] = useState<number | null>(null);
  const req = job.requisition;
  const draft = job.jd_draft;
  const editable = role === "hr" && ["draft", "open", "paused"].includes(job.status);
  const shown = job.jd_versions.find((v) => v.version === shownVersion) ?? job.jd_versions[0];

  const propose = async () => {
    setProposing(true);
    setError(null);
    try {
      await api(`/api/jobs/${job.id}/analyze`, role, { method: "POST" });
      onChanged();
      onProposed?.();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setProposing(false);
    }
  };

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

  const needRubric = editable && (!job.latest_rubric || job.rubric_outdated);

  return (
    <div className="space-y-4">
      {needRubric ? (
        <div className="flex flex-col gap-3 rounded-xl border-l-4 border-orange bg-orange/5 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="font-bold text-navy">{job.latest_rubric ? "JD đã đổi sau khi đề xuất rubric" : "Chưa có rubric"}</p>
            <p className="text-sm text-muted">Agent đọc JD phiên bản mới nhất và đề xuất bộ tiêu chí (khoảng 1 phút, 2–3 lượt gọi Gemini).</p>
          </div>
          <ConfirmButton
            loading={proposing}
            confirmTitle="Đề xuất rubric từ JD?"
            confirmText="Agent phân tích JD phiên bản mới nhất và tạo rubric nháp mới (tốn khoảng 2–3 lượt gọi Gemini). Rubric nháp cũ chưa gửi duyệt sẽ được thay thế."
            confirmLabel="Đề xuất rubric"
            onConfirm={propose}
          >
            Đề xuất rubric từ JD
          </ConfirmButton>
        </div>
      ) : null}
      <ErrorText message={error} />

      <Card
        title={`Nội dung JD – phiên bản ${shown?.version ?? 1}${shown && shown.version !== job.jd_version ? " (bản cũ)" : ""}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {job.jd_versions.length > 1 ? (
              <select
                className={`${inputClass} w-auto`}
                value={shown?.version}
                onChange={(e) => setShownVersion(Number(e.target.value))}
                aria-label="Chọn phiên bản JD"
              >
                {job.jd_versions.map((v) => (
                  <option key={v.id} value={v.version}>
                    Phiên bản {v.version} · {v.source_label}
                  </option>
                ))}
              </select>
            ) : null}
            {editable && !editing ? (
              <Button variant="secondary" size="sm" onClick={() => { setText(job.raw_text); setEditing(true); }}>
                Tự sửa JD
              </Button>
            ) : null}
          </div>
        }
      >
        {shown ? (
          <Hint>
            {shown.source_label} · {fmtTime(shown.created_at)}
            {shown.note ? ` · theo yêu cầu: “${shown.note}”` : ""}
          </Hint>
        ) : null}
        {editing ? (
          <>
            <textarea className={`${inputClass} min-h-[24rem] font-sans`} value={text} onChange={(e) => setText(e.target.value)} />
            <ErrorText message={error} />
            <div className="flex flex-wrap gap-2">
              <Button loading={busy} onClick={save}>
                Lưu thành phiên bản mới
              </Button>
              <Button variant="ghost" onClick={() => { setEditing(false); setText(job.raw_text); }}>
                Hủy
              </Button>
            </div>
          </>
        ) : (
          <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap font-sans text-sm leading-relaxed">{shown?.text ?? job.raw_text}</pre>
        )}
      </Card>
      <AgentChat job={job} onChanged={onChanged} />
      {req || draft ? (
        <details className="rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
          <summary className="cursor-pointer font-semibold text-navy">Yêu cầu tuyển dụng ban đầu và ghi chú của agent</summary>
          <div className="mt-4 space-y-4">

      {req ? (
        <Card title="Yêu cầu tuyển dụng (đầu vào của Job Creation Agent)">
          <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[10rem_1fr]">
            <dt className="text-muted">Vị trí</dt>
            <dd>{req.title}</dd>
            <dt className="text-muted">Cấp bậc · số lượng</dt>
            <dd>
              {req.level ? `${LEVEL_LABEL[req.level]} · ` : ""}{req.headcount} người
            </dd>
            {req.department ? (
              <>
                <dt className="text-muted">Bộ phận</dt>
                <dd>{req.department}</dd>
              </>
            ) : null}
            {req.hiring_manager ? (
              <>
                <dt className="text-muted">Người phụ trách</dt>
                <dd>{req.hiring_manager}</dd>
              </>
            ) : null}
            {req.brief ? (
              <>
                <dt className="text-muted">Mô tả ngắn (HR)</dt>
                <dd className="whitespace-pre-line">{req.brief}</dd>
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
        <Card title="Agent đã làm gì ở bản JD đầu tiên">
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

          </div>
        </details>
      ) : null}
    </div>
  );
}
