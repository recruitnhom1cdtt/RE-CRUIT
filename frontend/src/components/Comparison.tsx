"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Legend, Tooltip } from "recharts";
import { StatusPill } from "@/components/EvidenceBreakdown";
import { Card, ErrorText } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import { PRIORITY_LABEL, type RunResults } from "@/lib/types";

const MAX_RADAR = 3;
// Validated categorical palette, distinct in light & dark; the table carries the same data.
const SERIES_COLORS = ["#2563eb", "#d97706", "#059669"];

export function Comparison({ runId }: { runId: number }) {
  const { role } = useRole();
  const [res, setRes] = useState<RunResults | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<RunResults>(`/api/runs/${runId}/results`, role)
      .then((r) => {
        setRes(r);
        setSelected(r.rows.slice(0, 2).map((x) => x.candidate_id));
      })
      .catch((e: ApiError) => setError(e.message));
  }, [runId, role]);

  const radarData = useMemo(() => {
    if (!res) return [];
    return res.competency_groups.map((g) => {
      const point: Record<string, string | number> = { axis: g };
      selected.forEach((cid) => (point[cid] = res.group_scores[cid]?.[g] ?? 0));
      return point;
    });
  }, [res, selected]);

  if (error) return <ErrorText message={error} />;
  if (!res || res.rows.length === 0) return null;

  const toggle = (cid: string) =>
    setSelected((s) => (s.includes(cid) ? s.filter((x) => x !== cid) : s.length >= MAX_RADAR ? s : [...s, cid]));

  return (
    <>
      <Card title="Shortlist tham khảo">
        <p className="mb-3 text-sm text-muted">{res.notice}</p>
        <ol className="space-y-3">
          {res.rows.map((r) => (
            <li key={r.candidate_id} className="rounded-md border border-border p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <span className="text-sm text-muted">#{r.rank}</span>
                  <Link href={`/runs/${runId}/candidates/${r.candidate_id}`} className="font-mono font-medium text-accent hover:underline">
                    {r.candidate_id}
                  </Link>
                  <span className="text-lg font-semibold tabular-nums">{r.total_score.toFixed(1)}</span>
                  {r.must_have_flags.length ? (
                    <span className="text-sm text-amber-700 dark:text-amber-400">⚑ {r.must_have_flags.length} Must-have chưa đủ bằng chứng</span>
                  ) : null}
                </div>
                <label className="flex items-center gap-1 text-sm">
                  <input
                    type="checkbox"
                    checked={selected.includes(r.candidate_id)}
                    disabled={!selected.includes(r.candidate_id) && selected.length >= MAX_RADAR}
                    onChange={() => toggle(r.candidate_id)}
                  />
                  So sánh trên Radar
                </label>
              </div>
              <p className="mt-1 text-sm">{r.explanation}</p>
            </li>
          ))}
        </ol>
      </Card>

      <Card title={`Radar Chart theo nhóm năng lực (tối đa ${MAX_RADAR} ứng viên)`}>
        {selected.length === 0 ? (
          <p className="text-sm text-muted">Chọn ứng viên ở danh sách trên để so sánh.</p>
        ) : (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <div className="h-80 w-full">
              <ResponsiveContainer>
                <RadarChart data={radarData} outerRadius="70%">
                  <PolarGrid stroke="var(--border)" />
                  <PolarAngleAxis dataKey="axis" tick={{ fill: "var(--foreground)", fontSize: 11 }} />
                  <PolarRadiusAxis domain={[0, 100]} tick={{ fill: "var(--muted)", fontSize: 10 }} angle={90} />
                  {selected.map((cid, i) => (
                    <Radar key={cid} name={cid} dataKey={cid} stroke={SERIES_COLORS[i]} fill={SERIES_COLORS[i]} fillOpacity={0.12} strokeWidth={2} />
                  ))}
                  <Legend />
                  <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)" }} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
            <table className="h-fit text-sm">
              <thead className="text-left text-muted">
                <tr>
                  <th className="py-1 pr-2">Nhóm năng lực</th>
                  {selected.map((cid) => (
                    <th key={cid} className="py-1 pr-2 text-right font-mono">
                      {cid}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {res.competency_groups.map((g) => (
                  <tr key={g} className="border-t border-border">
                    <td className="py-1 pr-2">{g}</td>
                    {selected.map((cid) => (
                      <td key={cid} className="py-1 pr-2 text-right tabular-nums">
                        {(res.group_scores[cid]?.[g] ?? 0).toFixed(1)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-2 text-xs text-muted">Thứ tự trục cố định theo rubric. Điểm nhóm 0–100 do Python tính.</p>
      </Card>

      <Card title="Bảng so sánh theo tiêu chí">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-muted">
              <tr>
                <th className="py-2 pr-2">Tiêu chí</th>
                {res.rows.map((r) => (
                  <th key={r.candidate_id} className="py-2 pr-2 font-mono">
                    {r.candidate_id}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {res.criteria.map((c, idx) => (
                <tr key={c.criterion_id} className="border-t border-border">
                  <td className="py-2 pr-2">
                    <span className="mr-1 text-xs text-muted">{c.criterion_id}</span>
                    {c.name}
                    <div className="text-xs text-muted">
                      {PRIORITY_LABEL[c.priority]} · {c.weight_normalized.toFixed(1)}%
                    </div>
                  </td>
                  {res.rows.map((r) => (
                    <td key={r.candidate_id} className="py-2 pr-2">
                      <StatusPill status={r.cells[idx].status} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
