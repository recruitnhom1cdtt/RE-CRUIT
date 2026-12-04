"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Button, Card, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { fmtTime, pill } from "@/lib/format";
import { useRole } from "@/lib/role";
import type { AgentRunRow, WorkflowEventRow } from "@/lib/types";

const EVENT_STATUS: Record<string, { label: string; tone: Parameters<typeof pill>[0] }> = {
  pending: { label: "Chờ xử lý", tone: "gray" },
  running: { label: "Đang chạy", tone: "navy" },
  done: { label: "Xong", tone: "green" },
  failed: { label: "Lỗi", tone: "red" },
  skipped: { label: "Bỏ qua", tone: "gray" },
};

type EventDetail = WorkflowEventRow & { payload: Record<string, unknown>; agent_runs: AgentRunRow[] };

function WorkflowsPage() {
  const { role } = useRole();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [events, setEvents] = useState<WorkflowEventRow[] | null>(null);
  const [runs, setRuns] = useState<AgentRunRow[] | null>(null);
  const [open, setOpen] = useState<EventDetail | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"events" | "runs">("events");

  const load = useCallback(() => {
    api<WorkflowEventRow[]>(`/api/workflows/events${status ? `?status=${status}` : ""}`, role)
      .then(setEvents)
      .catch((e: ApiError) => setError(e.message));
    api<AgentRunRow[]>("/api/workflows/agent-runs", role).then(setRuns).catch(() => undefined);
  }, [role, status]);
  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [load]);

  const show = async (id: number) => {
    if (open?.id === id) return setOpen(null);
    try {
      setOpen(await api<EventDetail>(`/api/workflows/events/${id}`, role));
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  const retry = async (id: number) => {
    setBusy(id);
    setError(null);
    try {
      await api(`/api/workflows/events/${id}/retry`, role, { method: "POST" });
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Giám sát workflow"
        subtitle="Mỗi sự kiện nghiệp vụ được Recruitment Orchestrator ghi lại, xử lý đúng một lần (chống trùng), tự thử lại một lần khi lỗi tạm thời. Sự kiện lỗi có thể chạy lại."
      />
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => setView("events")} className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ${view === "events" ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border"}`}>
          Sự kiện
        </button>
        <button type="button" onClick={() => setView("runs")} className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ${view === "runs" ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border"}`}>
          Lượt chạy của agent
        </button>
        {view === "events" ? (
          <span className="ml-2 flex flex-wrap gap-2">
            {["", "pending", "running", "done", "failed"].map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setStatus(s)}
                className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${status === s ? "bg-orange text-white ring-orange" : "bg-surface text-muted ring-border"}`}
              >
                {s ? EVENT_STATUS[s].label : "Mọi trạng thái"}
              </button>
            ))}
          </span>
        ) : null}
      </div>
      <ErrorText message={error} />

      {view === "events" ? (
        <Card>
          {events === null ? (
            <Loading />
          ) : events.length === 0 ? (
            <Hint>Chưa có sự kiện nào.</Hint>
          ) : (
            <ul className="divide-y divide-border">
              {events.map((e) => (
                <li key={e.id} className="py-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <button type="button" className="min-w-0 text-left" onClick={() => show(e.id)}>
                      <span className="font-semibold text-navy">{e.label}</span>
                      <span className="ml-2 text-xs text-muted">
                        #{e.id} · {e.entity_type} {e.entity_id} · {fmtTime(e.created_at)}
                        {e.attempts > 1 ? ` · ${e.attempts} lần thử` : ""}
                      </span>
                    </button>
                    <span className="flex items-center gap-2">
                      <span className={pill(EVENT_STATUS[e.status]?.tone ?? "gray")}>{EVENT_STATUS[e.status]?.label ?? e.status}</span>
                      {e.status === "failed" && role === "hr" ? (
                        <Button size="sm" variant="secondary" loading={busy === e.id} onClick={() => retry(e.id)}>
                          Chạy lại
                        </Button>
                      ) : null}
                    </span>
                  </div>
                  {e.error ? <p className="mt-1 text-sm text-red-600">{e.error}</p> : null}
                  {open?.id === e.id ? (
                    <div className="mt-2 space-y-1 rounded-lg bg-background p-3 text-sm">
                      {open.agent_runs.length === 0 ? <p className="text-muted">Sự kiện chỉ ghi nhận, không cần agent xử lý.</p> : null}
                      {open.agent_runs.map((r) => (
                        <p key={r.id}>
                          <b>{r.agent_label}</b> · {r.status === "failed" ? <span className="text-red-600">lỗi: {r.error}</span> : r.output_summary ?? r.status}
                          {r.duration_ms !== null ? <span className="text-muted"> · {(r.duration_ms / 1000).toFixed(1)} giây</span> : null}
                        </p>
                      ))}
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : (
        <Card>
          {runs === null ? (
            <Loading />
          ) : (
            <ul className="divide-y divide-border">
              {runs.map((r) => (
                <li key={r.id} className="flex flex-wrap items-start justify-between gap-2 py-2 text-sm">
                  <span className="min-w-0">
                    <b className="text-navy">{r.agent_label}</b>
                    <span className="text-xs text-muted">
                      {" "}
                      · {r.input_ref}
                      {r.event_id ? ` · sự kiện #${r.event_id}` : ""}
                    </span>
                    <span className={`block ${r.status === "failed" ? "text-red-600" : "text-muted"}`}>{r.error ?? r.output_summary ?? ""}</span>
                  </span>
                  <span className="shrink-0 text-xs text-muted">
                    {r.status === "running" ? "Đang chạy · " : ""}
                    {fmtTime(r.created_at)}
                    {r.duration_ms !== null ? ` · ${(r.duration_ms / 1000).toFixed(1)} giây` : ""}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <WorkflowsPage />
    </Suspense>
  );
}
