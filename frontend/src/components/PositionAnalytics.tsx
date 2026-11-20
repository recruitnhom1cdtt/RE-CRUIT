"use client";

/**
 * Position-level statistics over every scored candidate of one rubric version (all screening runs):
 * key figures, score distribution, coverage per criterion, and a radar where the user picks any
 * candidates (up to 3) against the position average. Data: GET /api/jobs/{id}/analytics.
 */
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  Cell,
  LabelList,
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DecisionBadge } from "@/components/DecisionPanel";
import { Card, ErrorText, Loading, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { cleanFilename } from "@/lib/identity";
import { useRole } from "@/lib/role";
import type { Decision, RequirementStatus } from "@/lib/types";

type AnalyticsCandidate = {
  candidate_id: string;
  run_id: number;
  full_name: string | null;
  original_filename: string | null;
  total_score: number;
  must_have_flags: string[];
  group_scores: Record<string, number>;
  statuses: Record<string, RequirementStatus>;
  decision: Decision | null;
};
type Analytics = {
  rubrics: { rubric_id: number; version: number; candidates: number }[];
  rubric_id: number | null;
  rubric_version?: number;
  competency_groups: string[];
  criteria: { criterion_id: string; name: string; priority: string }[];
  coverage: { criterion_id: string; name: string; priority: string; counts: Record<RequirementStatus, number> }[];
  candidates: AnalyticsCandidate[];
  summary: {
    count: number;
    mean: number | null;
    median: number | null;
    max: number | null;
    min: number | null;
    with_must_have_flags: number;
    decisions: Record<string, number>;
    group_avg: Record<string, number>;
  } | null;
};

const MAX_PICK = 3;
const SERIES = ["#0b2a8f", "#f7941d", "#0d9488"];
const NAVY = "#0b2a8f";
const NAVY_LIGHT = "#9db4ec";
const ORANGE = "#f7941d";
const STATUS_ORDER: RequirementStatus[] = ["supported", "partial", "insufficient_information", "missing"];
const BINS = ["0–20", "20–40", "40–60", "60–80", "80–100"];

const label = (c: AnalyticsCandidate) => c.full_name || cleanFilename(c.original_filename) || c.candidate_id;

function Stat({ value, caption }: { value: string; caption: string }) {
  return (
    <div className="rounded-xl bg-surface px-4 py-3 ring-1 ring-border">
      <p className="text-3xl font-extrabold text-navy tabular-nums">{value}</p>
      <p className="text-sm text-muted">{caption}</p>
    </div>
  );
}

export function PositionAnalytics({ jobId }: { jobId: number }) {
  const { role } = useRole();
  const [rubricId, setRubricId] = useState<number | null>(null);
  const [data, setData] = useState<Analytics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [query, setQuery] = useState("");

  useEffect(() => {
    const q = rubricId ? `?rubric_id=${rubricId}` : "";
    api<Analytics>(`/api/jobs/${jobId}/analytics${q}`, role)
      .then((d) => {
        setData(d);
        const top = [...d.candidates].sort((a, b) => b.total_score - a.total_score).slice(0, 2);
        setPicked(top.map((c) => c.candidate_id));
      })
      .catch((e: ApiError) => setError(e.message));
  }, [jobId, role, rubricId]);

  const byId = useMemo(() => Object.fromEntries((data?.candidates ?? []).map((c) => [c.candidate_id, c])), [data]);

  const histogram = useMemo(() => {
    const counts = BINS.map((b) => ({ bin: b, "Số ứng viên": 0 }));
    (data?.candidates ?? []).forEach((c) => {
      counts[Math.min(4, Math.floor(c.total_score / 20))]["Số ứng viên"] += 1;
    });
    return counts;
  }, [data]);

  const coverage = useMemo(
    () =>
      (data?.coverage ?? [])
        .map((r) => {
          const total = STATUS_ORDER.reduce((n, s) => n + (r.counts[s] ?? 0), 0) || 1;
          const full = Math.round(((r.counts.supported ?? 0) * 100) / total);
          const part = Math.round(((r.counts.partial ?? 0) * 100) / total);
          const short = r.name.length > 26 ? r.name.slice(0, 25) + "…" : r.name;
          return { name: short, full: r.name, "Đáp ứng": full, "Một phần": part, total: full + part };
        })
        .sort((a, b) => a.total - b.total),
    [data],
  );

  const radar = useMemo(() => {
    if (!data?.summary) return [];
    return data.competency_groups.map((g) => {
      const point: Record<string, string | number> = { axis: g, avg: data.summary!.group_avg[g] ?? 0 };
      picked.forEach((id) => (point[id] = byId[id]?.group_scores[g] ?? 0));
      return point;
    });
  }, [data, picked, byId]);

  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    return [...(data?.candidates ?? [])]
      .filter((c) => !q || [c.full_name, c.original_filename, c.candidate_id].some((v) => v?.toLowerCase().includes(q)))
      .sort((a, b) => b.total_score - a.total_score);
  }, [data, query]);

  if (error) return <ErrorText message={error} />;
  if (!data) return <Loading />;
  if (!data.summary || data.candidates.length === 0) return null;
  const s = data.summary;

  const toggle = (id: string) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length >= MAX_PICK ? p : [...p, id]));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <span className="brand-dash" aria-hidden />
        <h2 className="text-xl font-bold text-navy">Thống kê & so sánh ứng viên</h2>
        {data.rubrics.length > 1 ? (
          <label className="flex items-center gap-2 text-sm">
            <span className="text-muted">Rubric:</span>
            <select
              className={`${inputClass} w-auto`}
              value={data.rubric_id ?? ""}
              onChange={(e) => setRubricId(Number(e.target.value))}
              aria-label="Chọn phiên bản rubric để thống kê"
            >
              {data.rubrics.map((r) => (
                <option key={r.rubric_id} value={r.rubric_id}>
                  Phiên bản {r.version} ({r.candidates} ứng viên)
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span className="text-sm text-muted">Rubric phiên bản {data.rubric_version}</span>
        )}
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat value={String(s.count)} caption="ứng viên đã chấm" />
        <Stat value={s.mean?.toFixed(1) ?? "–"} caption="điểm trung bình" />
        <Stat value={String(s.with_must_have_flags)} caption="có cờ Must-have" />
        <Stat value={String(s.decisions.interview ?? 0)} caption="đã mời phỏng vấn" />
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_1.4fr]">
        <Card title="Phân bố điểm">
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart data={histogram} margin={{ top: 24, right: 4, left: 4, bottom: 0 }}>
                <XAxis dataKey="bin" tickLine={false} axisLine={{ stroke: "#e3e8f2" }} tick={{ fontSize: 13, fill: "#5b6785" }} />
                <YAxis hide allowDecimals={false} />
                <Tooltip cursor={{ fill: "#eef2f9" }} />
                <Bar dataKey="Số ứng viên" radius={[8, 8, 0, 0]} maxBarSize={56}>
                  {histogram.map((h, i) => (
                    <Cell key={h.bin} fill={i >= 3 ? NAVY : NAVY_LIGHT} />
                  ))}
                  <LabelList dataKey="Số ứng viên" position="top" style={{ fontSize: 14, fontWeight: 700, fill: NAVY }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Tỷ lệ ứng viên đáp ứng từng tiêu chí">
          <div style={{ height: Math.max(240, coverage.length * 30 + 40) }}>
            <ResponsiveContainer>
              <BarChart data={coverage} layout="vertical" margin={{ top: 0, right: 36, left: 0, bottom: 0 }} barCategoryGap={6}>
                <XAxis type="number" domain={[0, 100]} hide />
                <YAxis type="category" dataKey="name" width={190} tickLine={false} axisLine={false} tick={{ fontSize: 13, fill: "#0d1b4c" }} />
                <Tooltip cursor={{ fill: "#eef2f9" }} formatter={(v) => `${v}%`} labelFormatter={(_, p) => p?.[0]?.payload?.full ?? ""} />
                <Bar dataKey="Đáp ứng" stackId="a" fill={NAVY} />
                <Bar dataKey="Một phần" stackId="a" fill={ORANGE} radius={[0, 6, 6, 0]}>
                  <LabelList dataKey="total" position="right" formatter={(v) => `${v}%`} style={{ fontSize: 12, fontWeight: 700, fill: "#5b6785" }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="flex gap-4 text-sm text-muted">
            <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm" style={{ background: NAVY }} />Đáp ứng</span>
            <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm" style={{ background: ORANGE }} />Một phần</span>
            <span>Tiêu chí yếu nhất ở trên cùng</span>
          </div>
        </Card>
      </div>

      <Card title="Biểu đồ Radar: chọn tối đa 3 ứng viên">
        <div className="grid gap-5 lg:grid-cols-[1fr_1.2fr]">
          <div className="space-y-2">
            <input
              className={inputClass}
              placeholder="Tìm theo tên, tên file hoặc mã ứng viên"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Tìm ứng viên để so sánh"
            />
            <ul className="max-h-80 divide-y divide-border overflow-auto rounded-lg ring-1 ring-border">
              {list.map((c) => {
                const on = picked.includes(c.candidate_id);
                const idx = picked.indexOf(c.candidate_id);
                return (
                  <li key={c.candidate_id} className="flex items-center gap-2 px-3 py-2.5 text-[15px]">
                    <input
                      type="checkbox"
                      checked={on}
                      disabled={!on && picked.length >= MAX_PICK}
                      onChange={() => toggle(c.candidate_id)}
                      aria-label={`So sánh ${label(c)}`}
                    />
                    {on ? <span className="h-2.5 w-2.5 rounded-full" style={{ background: SERIES[idx] }} /> : null}
                    <Link href={`/runs/${c.run_id}/candidates/${c.candidate_id}`} className="flex-1 truncate text-accent hover:underline">
                      {label(c)}
                    </Link>
                    {c.must_have_flags.length ? <span className="text-xs text-amber-700">⚑ {c.must_have_flags.length}</span> : null}
                    <DecisionBadge decision={c.decision} />
                    <span className="w-12 text-right font-semibold tabular-nums">{c.total_score.toFixed(1)}</span>
                  </li>
                );
              })}
            </ul>
          </div>
          <div>
            <div className="h-80">
              <ResponsiveContainer>
                <RadarChart data={radar} outerRadius="62%">
                  <PolarGrid />
                  <PolarAngleAxis dataKey="axis" tick={{ fontSize: 12, fill: "#0d1b4c" }} />
                  <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                  <Radar name="Trung bình vị trí" dataKey="avg" stroke="#94a3b8" strokeWidth={2} strokeDasharray="5 4" fill="none" />
                  {picked.map((id, i) => (
                    <Radar key={id} name={byId[id] ? label(byId[id]) : id} dataKey={id} stroke={SERIES[i]} strokeWidth={2.5} fill={SERIES[i]} fillOpacity={0.12} />
                  ))}
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Tooltip />
                </RadarChart>
              </ResponsiveContainer>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-muted">
                  <tr>
                    <th className="py-1 pr-2">Nhóm năng lực</th>
                    <th className="py-1 pr-2 text-right">TB vị trí</th>
                    {picked.map((id, i) => (
                      <th key={id} className="py-1 pr-2 text-right" style={{ color: SERIES[i] }}>
                        {byId[id] ? label(byId[id]) : id}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {radar.map((r) => (
                    <tr key={String(r.axis)} className="border-t border-border">
                      <td className="py-1 pr-2">{r.axis}</td>
                      <td className="py-1 pr-2 text-right tabular-nums">{Number(r.avg).toFixed(0)}</td>
                      {picked.map((id) => (
                        <td key={id} className="py-1 pr-2 text-right tabular-nums">
                          {Number(r[id] ?? 0).toFixed(0)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
}
