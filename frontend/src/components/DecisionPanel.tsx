"use client";

import { useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Button, Card, ErrorText, Hint, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { ROLE_LABELS, type Role, useRole } from "@/lib/role";
import { DECISION_BADGE, DECISION_LABEL, type Decision, type DecisionStatus } from "@/lib/types";

const OPTIONS: DecisionStatus[] = ["considering", "interview", "not_suitable"];

/** Badge for a recorded human decision, or "Chưa quyết định". */
export function DecisionBadge({ decision }: { decision: Decision | null | undefined }) {
  return decision ? (
    <Badge variant={DECISION_BADGE[decision.status]} label={DECISION_LABEL[decision.status]} />
  ) : (
    <span className="text-xs text-muted">Chưa quyết định</span>
  );
}

/**
 * HR / Hiring Manager record their own decision on a candidate. The AI never sets or suggests a decision;
 * score and Must-have flags are information only.
 */
export function DecisionPanel({ runId, candidateId }: { runId: string; candidateId: string }) {
  const { role } = useRole();
  const [decision, setDecision] = useState<Decision | null | undefined>(undefined);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Record<string, Decision>>(`/api/runs/${runId}/decisions`, role)
      .then((m) => {
        setDecision(m[candidateId] ?? null);
        setNote(m[candidateId]?.note ?? "");
      })
      .catch(() => setDecision(null));
  }, [runId, candidateId, role]);

  const save = async (status: DecisionStatus | "none") => {
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ decision: Decision | null }>(`/api/runs/${runId}/candidates/${candidateId}/decision`, role, {
        method: "PUT",
        body: JSON.stringify({ status, note }),
      });
      setDecision(r.decision);
      if (!r.decision) setNote("");
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Quyết định của con người">
      <Hint>
        HR và Hiring Manager tự quyết định. Hệ thống không tự đưa ứng viên vào hay loại khỏi danh sách; điểm số và cờ Must-have chỉ là thông
        tin tham khảo.
      </Hint>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-muted">Hiện tại:</span>
        <DecisionBadge decision={decision} />
        {decision ? (
          <span className="text-xs text-muted">
            bởi {ROLE_LABELS[decision.decided_by_role as Role] ?? decision.decided_by_role} lúc {new Date(decision.decided_at).toLocaleString("vi-VN")}
          </span>
        ) : null}
      </div>
      <textarea
        className={inputClass}
        rows={2}
        maxLength={2000}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Ghi chú lý do (không bắt buộc), ví dụ: cần hỏi thêm về SQL khi phỏng vấn"
        aria-label="Ghi chú quyết định"
      />
      <div className="flex flex-wrap gap-2">
        {OPTIONS.map((s) => (
          <Button key={s} size="sm" variant={decision?.status === s ? "primary" : "secondary"} onClick={() => save(s)} loading={busy}>
            {DECISION_LABEL[s]}
          </Button>
        ))}
        {decision ? (
          <Button size="sm" variant="ghost" onClick={() => save("none")} loading={busy}>
            Bỏ quyết định
          </Button>
        ) : null}
      </div>
      <ErrorText message={error} />
    </Card>
  );
}
