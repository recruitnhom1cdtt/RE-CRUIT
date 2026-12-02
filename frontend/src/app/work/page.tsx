"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { VStack } from "@astryxdesign/core/VStack";
import { AgentActivity } from "@/components/AgentActivity";
import { Card, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { ROLE_LABELS, useRole } from "@/lib/role";
import type { PipelineRow, WorkTask } from "@/lib/types";

/** Approval by exception: the agents do the routine steps; this page lists only what needs a person. */
export default function WorkPage() {
  const { role } = useRole();
  const [tasks, setTasks] = useState<WorkTask[] | null>(null);
  const [pipeline, setPipeline] = useState<PipelineRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTasks(null);
    api<WorkTask[]>("/api/agent/tasks", role).then(setTasks).catch((e: ApiError) => { setTasks([]); setError(e.message); });
    api<PipelineRow[]>("/api/agent/pipeline", role).then(setPipeline).catch(() => setPipeline([]));
  }, [role]);

  return (
    <VStack gap={6}>
      <PageHeader
        title="Việc cần bạn"
        subtitle={`Agent tự làm các bước thường lệ (soạn JD, đề xuất rubric, xếp CV vào vị trí, chấm theo rubric đã khóa). Trang này chỉ liệt kê việc cần ${ROLE_LABELS[role]} quyết định.`}
      />
      <ErrorText message={error} />

      <Card title="Việc đang chờ">
        {!tasks ? (
          <Loading />
        ) : tasks.length === 0 ? (
          <Hint>Không có việc nào đang chờ bạn.</Hint>
        ) : (
          <ul className="space-y-2">
            {tasks.map((t, i) => (
              <li key={i} className="rounded-md border border-border p-3">
                <Link href={t.href} className="font-medium underline">
                  {t.title}
                </Link>
                <p className="text-sm text-muted">{t.detail}</p>
              </li>
            ))}
          </ul>
        )}
        <p className="text-sm">
          <Link href="/requisitions/new" className="underline">
            + Tạo yêu cầu tuyển dụng mới (JD Agent soạn JD)
          </Link>
        </p>
      </Card>

      <Card title="Tiến độ tuyển dụng theo vị trí">
        {!pipeline ? (
          <Loading />
        ) : pipeline.length === 0 ? (
          <Hint>Chưa có vị trí nào.</Hint>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-muted">
                <tr>
                  <th className="py-1 pr-3">Vị trí</th>
                  <th className="py-1 pr-3">Giai đoạn</th>
                  <th className="py-1 pr-3 text-right">Cần tuyển</th>
                  <th className="py-1 pr-3 text-right">CV</th>
                  <th className="py-1 pr-3 text-right">Đã chấm</th>
                  <th className="py-1 pr-3 text-right">Mời PV</th>
                  <th className="py-1 pr-3 text-right">Cân nhắc</th>
                  <th className="py-1 text-right">Không phù hợp</th>
                </tr>
              </thead>
              <tbody>
                {pipeline.map((p) => (
                  <tr key={p.job_id} className="border-t border-border">
                    <td className="py-1 pr-3">
                      <Link href={`/jobs/${p.job_id}`} className="underline">
                        {p.title}
                      </Link>
                      {p.origin === "jd_agent" ? <Badge variant="info" label="JD do agent soạn" /> : null}
                    </td>
                    <td className="py-1 pr-3">{p.stage}</td>
                    <td className="py-1 pr-3 text-right">{p.headcount ?? "–"}</td>
                    <td className="py-1 pr-3 text-right">{p.cv_count}</td>
                    <td className="py-1 pr-3 text-right">{p.scored}</td>
                    <td className="py-1 pr-3 text-right">{p.interview}</td>
                    <td className="py-1 pr-3 text-right">{p.considering}</td>
                    <td className="py-1 text-right">{p.not_suitable}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <AgentActivity limit={40} title="Nhật ký chung: agent đã làm gì, con người đã quyết gì" />
    </VStack>
  );
}
