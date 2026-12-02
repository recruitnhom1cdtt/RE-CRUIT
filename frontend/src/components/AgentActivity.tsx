"use client";

import { useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Card, Hint } from "@/components/ui";
import { api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { AgentAction } from "@/lib/types";

const ACTOR: Record<string, string> = {
  jd_agent: "JD Agent",
  intake_agent: "Agent nhận CV",
  rediscovery_agent: "Agent tìm lại CV",
  screening_agent: "Agent sàng lọc",
  hr: "HR",
  hiring_manager: "Hiring Manager",
};

/** What the agents did (and why) and what people did at the review gates, newest first. */
export function AgentActivity({ jobId, limit = 30, title = "Nhật ký agent và quyết định của con người" }: {
  jobId?: number;
  limit?: number;
  title?: string;
}) {
  const { role } = useRole();
  const [items, setItems] = useState<AgentAction[] | null>(null);
  useEffect(() => {
    const q = new URLSearchParams({ limit: String(limit) });
    if (jobId) q.set("job_id", String(jobId));
    api<AgentAction[]>(`/api/agent/actions?${q}`, role).then(setItems).catch(() => setItems([]));
  }, [jobId, limit, role]);

  return (
    <Card title={title}>
      {!items ? null : items.length === 0 ? (
        <Hint>Chưa có hoạt động nào.</Hint>
      ) : (
        <ol className="space-y-2 text-sm">
          {items.map((a) => (
            <li key={a.id} className="flex flex-wrap items-start gap-2 border-b border-border pb-2 last:border-0">
              <span className="w-32 shrink-0 text-xs text-muted">{new Date(a.created_at).toLocaleString("vi-VN")}</span>
              <Badge variant={a.is_agent ? "info" : "warning"} label={ACTOR[a.actor] ?? a.actor} />
              <span className="min-w-0 flex-1">{a.summary}</span>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
