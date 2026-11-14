"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Comparison } from "@/components/Comparison";
import { Button, Card, ErrorText } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import {
  PARSE_ERROR_LABEL,
  PARSE_STATUS_LABEL,
  RUN_STATUS_LABEL,
  WARNING_LABEL,
  type Identity,
  type ParseStatus,
  type Run,
} from "@/lib/types";

const PARSE_STYLE: Record<ParseStatus, string> = {
  parsed: "text-green-700 dark:text-green-400",
  needs_ocr: "text-amber-700 dark:text-amber-400",
  parse_failed: "text-red-700 dark:text-red-400",
  unreadable_file: "text-red-700 dark:text-red-400",
};

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const { role } = useRole();
  const [run, setRun] = useState<Run | null>(null);
  const [ids, setIds] = useState<Record<string, Identity> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Run>(`/api/runs/${id}`, role).then(setRun).catch((e: ApiError) => setError(e.message));
  }, [id, role]);

  useEffect(load, [load]);
  useEffect(() => {
    if (!run || (run.status !== "pending" && run.status !== "running")) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [run, load]);
  useEffect(() => {
    if (role !== "hr") setIds(null);
  }, [role]);

  const showIdentities = async () => {
    try {
      const rows = await api<Identity[]>(`/api/runs/${id}/identities`, role);
      setIds(Object.fromEntries(rows.map((r) => [r.candidate_id, r])));
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  if (!run) return <ErrorText message={error} />;
  const busy = run.status === "pending" || run.status === "running";
  const parsed = run.candidates.filter((c) => c.parse_status === "parsed").length;

  return (
    <div className="space-y-6">
      <div>
        <Link href={`/jobs/${run.job_id}`} className="text-sm text-muted hover:underline">
          ← Về JD
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">Lượt sàng lọc #{run.id}</h1>
        <p className="text-sm text-muted">
          {RUN_STATUS_LABEL[run.status]}
          {busy ? " – đang đọc và ẩn danh CV…" : ` · ${parsed}/${run.candidates.length} CV đọc thành công`} ·{" "}
          <Link href={`/rubrics/${run.rubric_id}`} className="hover:underline">
            rubric #{run.rubric_id}
          </Link>
        </p>
      </div>

      <ErrorText message={error ?? run.error_message} />

      <Card
        title="Ứng viên"
        actions={
          role === "hr" ? (
            ids ? (
              <Button variant="secondary" onClick={() => setIds(null)}>
                Ẩn danh tính
              </Button>
            ) : (
              <Button variant="secondary" onClick={showIdentities} disabled={busy}>
                Hiện danh tính (chỉ HR)
              </Button>
            )
          ) : null
        }
      >
        {run.candidates.length === 0 ? (
          <p className="text-sm text-muted">{busy ? "Đang xử lý…" : "Không có CV."}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-muted">
                <tr>
                  <th className="py-2 pr-3">Mã ứng viên</th>
                  {ids ? <th className="py-2 pr-3">Danh tính (HR)</th> : null}
                  <th className="py-2 pr-3 text-right">Điểm</th>
                  <th className="py-2 pr-3">Cờ Must-have</th>
                  <th className="py-2 pr-3">Trạng thái đọc CV</th>
                  <th className="py-2 pr-3">Cảnh báo</th>
                  <th className="py-2">Trang</th>
                </tr>
              </thead>
              <tbody>
                {run.candidates.map((c) => (
                  <tr key={c.candidate_id} className="border-t border-border align-top">
                    <td className="py-2 pr-3 font-mono">
                      {c.parse_status === "parsed" ? (
                        <Link href={`/runs/${run.id}/candidates/${c.candidate_id}`} className="text-accent hover:underline">
                          {c.candidate_id}
                        </Link>
                      ) : (
                        c.candidate_id
                      )}
                    </td>
                    {ids ? (
                      <td className="py-2 pr-3">
                        <div>{ids[c.candidate_id]?.full_name ?? "—"}</div>
                        <div className="text-xs text-muted">{ids[c.candidate_id]?.original_filename}</div>
                      </td>
                    ) : null}
                    <td className="py-2 pr-3 text-right font-medium tabular-nums">
                      {c.total_score === null ? "—" : c.total_score.toFixed(1)}
                      {c.screening_error ? (
                        <div className="max-w-56 text-left text-xs font-normal text-red-700 dark:text-red-400">Chưa chấm được: {c.screening_error}</div>
                      ) : null}
                    </td>
                    <td className="py-2 pr-3">
                      {c.total_score === null ? (
                        <span className="text-muted">—</span>
                      ) : c.must_have_flags.length ? (
                        <span className="text-amber-700 dark:text-amber-400" title={c.must_have_flags.join(", ")}>
                          ⚑ {c.must_have_flags.length} tiêu chí
                        </span>
                      ) : (
                        <span className="text-muted">Không</span>
                      )}
                    </td>
                    <td className={`py-2 pr-3 ${PARSE_STYLE[c.parse_status]}`}>
                      {PARSE_STATUS_LABEL[c.parse_status]}
                      {c.parse_error && c.parse_status !== "parsed" ? (
                        <div className="text-xs text-muted">{PARSE_ERROR_LABEL[c.parse_error] ?? c.parse_error}</div>
                      ) : null}
                      {c.parse_status !== "parsed" ? <div className="text-xs text-muted">Không đưa vào chấm điểm.</div> : null}
                    </td>
                    <td className="py-2 pr-3">
                      {c.parse_warnings.length ? (
                        <ul className="space-y-0.5">
                          {c.parse_warnings.map((w) => (
                            <li key={w} className="text-amber-700 dark:text-amber-400">
                              {WARNING_LABEL[w] ?? w}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="py-2 tabular-nums">{c.page_count ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-xs text-muted">
          Điểm do Python tính theo rubric đã khóa. Bấm mã ứng viên để xem bằng chứng từng tiêu chí. Cờ Must-have hiển thị riêng, không tự động loại. AI không tự động loại hay tuyển ứng viên; Hiring Manager quyết định.
        </p>
      </Card>

      {!busy && run.candidates.some((c) => c.total_score !== null) ? <Comparison runId={run.id} /> : null}
    </div>
  );
}
