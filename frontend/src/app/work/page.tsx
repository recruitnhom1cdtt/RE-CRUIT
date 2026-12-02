"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { AgentActivity } from "@/components/AgentActivity";
import { MiniStepper } from "@/components/Flow";
import { Card, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { stageOf } from "@/lib/flow";
import { ROLE_LABELS, type Role, useRole } from "@/lib/role";
import type { PipelineRow, WorkTask } from "@/lib/types";

const OTHER: Record<Role, Role> = { hr: "hiring_manager", hiring_manager: "hr" };

/** Approval by exception: the agents do the routine steps; this page lists only what needs a person. */
export default function WorkPage() {
  const { role, setRole } = useRole();
  const [tasks, setTasks] = useState<WorkTask[] | null>(null);
  const [otherCount, setOtherCount] = useState(0);
  const [pipeline, setPipeline] = useState<PipelineRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const other = OTHER[role];

  useEffect(() => {
    setTasks(null);
    api<WorkTask[]>("/api/agent/tasks", role).then(setTasks).catch((e: ApiError) => { setTasks([]); setError(e.message); });
    // Gates the other role must pass (decisions on candidates are shared, so they are not counted twice).
    api<WorkTask[]>("/api/agent/tasks", other)
      .then((t) => setOtherCount(t.filter((x) => x.kind !== "decide_candidates").length))
      .catch(() => setOtherCount(0));
    api<PipelineRow[]>("/api/agent/pipeline", role).then(setPipeline).catch(() => setPipeline([]));
  }, [role, other]);

  return (
    <VStack gap={6}>
      <PageHeader
        title="Việc cần bạn"
        subtitle={
          <>
            Bạn đang ở vai trò <b>{ROLE_LABELS[role]}</b>. Agent tự làm các bước thường lệ; ở đây chỉ có những việc cần bạn quyết định, việc gấp
            nhất ở trên.
          </>
        }
      />
      <ErrorText message={error} />

      <div className="flex flex-wrap items-center gap-3">
        <Link href="/requisitions/new" className="skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md">
          <span>+ Mở vị trí mới</span>
        </Link>
        {role === "hr" ? (
          <Link href="/inbox" className="skew-btn navy-gradient px-5 py-2.5 text-sm text-white shadow-md">
            <span>Thả CV vào Hộp CV chung</span>
          </Link>
        ) : null}
      </div>

      <Card title={tasks ? `Việc đang chờ bạn (${tasks.length})` : "Việc đang chờ bạn"}>
        {!tasks ? (
          <Loading />
        ) : tasks.length === 0 ? (
          <Hint>Không có việc nào đang chờ bạn.</Hint>
        ) : (
          <ol className="space-y-2">
            {tasks.map((t, i) => (
              <li key={i} className="flex flex-col gap-2 rounded-lg border border-border p-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="font-semibold text-navy">{t.title}</p>
                  <p className="text-sm text-muted">{t.detail}</p>
                </div>
                <Link href={t.href} className="shrink-0 rounded-md bg-navy px-4 py-2 text-center text-sm font-semibold text-white hover:opacity-90">
                  Làm ngay →
                </Link>
              </li>
            ))}
          </ol>
        )}
        {otherCount > 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-orange/5 p-3 text-sm">
            <span>
              Có <b>{otherCount}</b> việc đang chờ <b>{ROLE_LABELS[other]}</b>.
            </span>
            <button type="button" onClick={() => setRole(other)} className="font-semibold text-accent hover:underline">
              Chuyển sang vai trò {ROLE_LABELS[other]} →
            </button>
          </div>
        ) : null}
      </Card>

      <Card title="Các vị trí đang tuyển: đang ở bước nào">
        {!pipeline ? (
          <Loading />
        ) : pipeline.length === 0 ? (
          <Hint>Chưa có vị trí nào. Bấm “Mở vị trí mới” để bắt đầu.</Hint>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-muted">
                <tr>
                  <th className="py-1 pr-3">Vị trí</th>
                  <th className="py-1 pr-3">Tiến độ</th>
                  <th className="py-1 pr-3 text-right">Cần tuyển</th>
                  <th className="py-1 pr-3 text-right">Đã chấm</th>
                  <th className="py-1 pr-3 text-right">Chờ quyết định</th>
                  <th className="py-1 text-right">Mời phỏng vấn</th>
                </tr>
              </thead>
              <tbody>
                {pipeline.map((p) => {
                  const decided = p.interview + p.considering + p.not_suitable;
                  const stage = stageOf({ latestStatus: p.rubric_status, hasLocked: p.rubric_status === "approved_locked", scored: p.scored, undecided: p.scored - decided });
                  return (
                    <tr key={p.job_id} className="border-t border-border">
                      <td className="py-2 pr-3">
                        <Link href={`/jobs/${p.job_id}`} className="font-medium text-accent hover:underline">
                          {p.title}
                        </Link>
                      </td>
                      <td className="py-2 pr-3">
                        <MiniStepper stage={stage} />
                      </td>
                      <td className="py-2 pr-3 text-right">{p.headcount ?? "–"}</td>
                      <td className="py-2 pr-3 text-right">{p.scored}</td>
                      <td className="py-2 pr-3 text-right">{Math.max(0, p.scored - decided) || "–"}</td>
                      <td className="py-2 text-right">{p.interview || "–"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <details className="rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
        <summary className="cursor-pointer font-semibold text-navy">Nhật ký: agent đã làm gì, con người đã quyết gì</summary>
        <div className="mt-3">
          <AgentActivity limit={40} title="Hoạt động gần đây" />
        </div>
      </details>
    </VStack>
  );
}
