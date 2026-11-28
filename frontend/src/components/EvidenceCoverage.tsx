"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { REQ_STATUS_LABEL, type Assessment, type RequirementStatus } from "@/lib/types";

const ORDER: RequirementStatus[] = ["supported", "partial", "insufficient_information", "missing"];
const COLOR: Record<RequirementStatus, string> = {
  supported: "#16a34a",
  partial: "#d97706",
  insufficient_information: "#64748b",
  missing: "#dc2626",
};

/**
 * Evidence coverage: share of the rubric WEIGHT that falls in each of the 4 statuses (deterministic, no LLM).
 * Unlike the score (partial counts 0.5), this shows where the evidence stands for each part of the rubric.
 */
export function EvidenceCoverage({ assessments }: { assessments: Assessment[] }) {
  const total = assessments.reduce((s, a) => s + (a.weight_normalized ?? 0), 0);
  if (!total) return null;
  const data = ORDER.map((st) => {
    const items = assessments.filter((a) => a.status === st);
    const w = items.reduce((s, a) => s + (a.weight_normalized ?? 0), 0);
    return { status: st, name: REQ_STATUS_LABEL[st], count: items.length, pct: Math.round((w / total) * 1000) / 10 };
  });
  const supported = data[0].pct;

  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="relative h-40 w-40 shrink-0" aria-label={`Độ phủ bằng chứng ${supported}%`}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data.filter((d) => d.pct > 0)} dataKey="pct" nameKey="name" innerRadius="62%" outerRadius="95%"
                 startAngle={90} endAngle={-270} stroke="none" isAnimationActive={false}>
              {data.filter((d) => d.pct > 0).map((d) => <Cell key={d.status} fill={COLOR[d.status]} />)}
            </Pie>
            <Tooltip formatter={(v) => `${String(v).replace(".", ",")}% trọng số`} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-semibold">{String(supported).replace(".", ",")}%</span>
          <span className="text-xs text-muted">đáp ứng</span>
        </div>
      </div>
      <ul className="space-y-1 text-sm">
        {data.map((d) => (
          <li key={d.status} className="flex items-center gap-2">
            <span className="inline-block h-3 w-3 rounded-sm" style={{ background: COLOR[d.status] }} />
            <span className="w-48">{d.name}</span>
            <span className="tabular-nums">{String(d.pct).replace(".", ",")}%</span>
            <span className="text-xs text-muted">({d.count} tiêu chí)</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
