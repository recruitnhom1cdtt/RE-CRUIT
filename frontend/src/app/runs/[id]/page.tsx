"use client";

// Trial page for the Astryx design system (Meta, beta). Logic is unchanged; only presentation moved
// to Astryx components. Backup of the previous version: D:\RE-CRUIT-backup\frontend_truoc_astryx_20261117.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { HStack } from "@astryxdesign/core/HStack";
import { Heading } from "@astryxdesign/core/Heading";
import { Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { Comparison } from "@/components/Comparison";
import { ErrorText, Loading } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import {
  PARSE_ERROR_LABEL,
  PARSE_STATUS_LABEL,
  RUN_STATUS_LABEL,
  WARNING_LABEL,
  type Identity,
  type ParseStatus,
  type QuestionsResponse,
  type Run,
  type RunStatus,
} from "@/lib/types";

const PARSE_BADGE: Record<ParseStatus, "success" | "warning" | "error"> = {
  parsed: "success",
  needs_ocr: "warning",
  parse_failed: "error",
  unreadable_file: "error",
};

const RUN_BADGE: Record<RunStatus, "neutral" | "info" | "success" | "warning" | "error"> = {
  pending: "neutral",
  running: "info",
  completed: "success",
  failed: "error",
  stopped: "warning",
};

export default function RunPage() {
  const { id } = useParams<{ id: string }>();
  const { role } = useRole();
  const [run, setRun] = useState<Run | null>(null);
  const [ids, setIds] = useState<Record<string, Identity> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [qCounts, setQCounts] = useState<Record<string, number>>({});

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

  // Number of suggested interview questions per scored candidate (shown as a link in the table).
  const scoredKey = run ? run.candidates.filter((c) => c.total_score !== null).map((c) => c.candidate_id).join(",") : "";
  useEffect(() => {
    if (!scoredKey) return;
    let cancelled = false;
    Promise.all(
      scoredKey.split(",").map((cid) =>
        api<QuestionsResponse>(`/api/runs/${id}/candidates/${cid}/questions`, role)
          .then((q) => [cid, q.questions.length] as const)
          .catch(() => [cid, -1] as const),
      ),
    ).then((pairs) => {
      if (!cancelled) setQCounts(Object.fromEntries(pairs));
    });
    return () => {
      cancelled = true;
    };
  }, [scoredKey, id, role]);

  const showIdentities = async () => {
    try {
      const rows = await api<Identity[]>(`/api/runs/${id}/identities`, role);
      setIds(Object.fromEntries(rows.map((r) => [r.candidate_id, r])));
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  if (!run) return error ? <ErrorText message={error} /> : <Loading />;
  const busy = run.status === "pending" || run.status === "running";
  const parsed = run.candidates.filter((c) => c.parse_status === "parsed").length;
  const errorMessage = error ?? run.error_message;

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Link href={`/jobs/${run.job_id}`} className="text-sm text-muted hover:underline">
          ← Về JD
        </Link>
        <HStack gap={3} vAlign="center" wrap="wrap">
          <Heading level={1}>Lượt sàng lọc #{run.id}</Heading>
          <Badge variant={RUN_BADGE[run.status] ?? "neutral"} label={RUN_STATUS_LABEL[run.status]} />
        </HStack>
        <Text type="supporting">
          {busy ? "Đang đọc và ẩn danh CV…" : `${parsed}/${run.candidates.length} CV đọc thành công`} ·{" "}
          <Link href={`/rubrics/${run.rubric_id}`} className="hover:underline">
            rubric #{run.rubric_id}
          </Link>
        </Text>
      </VStack>

      <ErrorText message={errorMessage} />
      {busy ? (
        <Banner
          status="info"
          title="Đang sàng lọc"
          description="Trang tự cập nhật mỗi 2 giây. Mỗi CV mất khoảng 30–60 giây; bạn có thể rời trang và quay lại sau."
          collapsible={false}
        />
      ) : null}

      <Card elevation="low">
        <VStack gap={4}>
          <HStack gap={2} vAlign="center" justify="between" wrap="wrap">
            <Heading level={2}>Ứng viên</Heading>
            {role === "hr" ? (
              ids ? (
                <Button variant="secondary" size="sm" label="Ẩn danh tính" onClick={() => setIds(null)} />
              ) : (
                <Button variant="secondary" size="sm" label="Hiện danh tính (chỉ HR)" onClick={showIdentities} isDisabled={busy} />
              )
            ) : null}
          </HStack>

          {run.candidates.length === 0 ? (
            <Text type="supporting">{busy ? "Đang xử lý…" : "Không có CV."}</Text>
          ) : (
            <Table density="balanced" dividers="rows" hasHover verticalAlign="top">
                <TableHeader>
                  <TableRow isHeaderRow>
                    <TableHeaderCell>Mã ứng viên</TableHeaderCell>
                    {ids ? <TableHeaderCell>Danh tính (HR)</TableHeaderCell> : null}
                    <TableHeaderCell>
                      <div className="text-right">Điểm</div>
                    </TableHeaderCell>
                    <TableHeaderCell>Cờ Must-have</TableHeaderCell>
                    <TableHeaderCell>Câu hỏi PV</TableHeaderCell>
                    <TableHeaderCell>Trạng thái đọc CV</TableHeaderCell>
                    <TableHeaderCell>Cảnh báo</TableHeaderCell>
                    <TableHeaderCell>Số trang</TableHeaderCell>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {run.candidates.map((c) => (
                    <TableRow key={c.candidate_id}>
                      <TableCell>
                        {c.parse_status === "parsed" ? (
                          <Link href={`/runs/${run.id}/candidates/${c.candidate_id}`} className="font-mono text-accent hover:underline">
                            {c.candidate_id}
                          </Link>
                        ) : (
                          <span className="font-mono">{c.candidate_id}</span>
                        )}
                      </TableCell>
                      {ids ? (
                        <TableCell>
                          <VStack gap={0.5}>
                            <Text>{ids[c.candidate_id]?.full_name ?? "—"}</Text>
                            <Text type="supporting" size="xsm">{ids[c.candidate_id]?.original_filename ?? ""}</Text>
                          </VStack>
                        </TableCell>
                      ) : null}
                      <TableCell>
                        <div className="text-right">
                          <Text weight="semibold" hasTabularNumbers>
                            {c.total_score === null ? "—" : c.total_score.toFixed(1)}
                          </Text>
                          {c.screening_error ? (
                            <div className="max-w-56 text-left text-xs text-red-700 dark:text-red-400">Chưa chấm được: {c.screening_error}</div>
                          ) : null}
                        </div>
                      </TableCell>
                      <TableCell>
                        {c.total_score === null ? (
                          <Text type="supporting">—</Text>
                        ) : c.must_have_flags.length ? (
                          <span title={c.must_have_flags.join(", ")}>
                            <Badge variant="warning" label={`⚑ ${c.must_have_flags.length} tiêu chí`} />
                          </span>
                        ) : (
                          <Badge variant="neutral" label="Không" />
                        )}
                      </TableCell>
                      <TableCell>
                        {c.total_score === null ? (
                          <Text type="supporting">—</Text>
                        ) : qCounts[c.candidate_id] === undefined ? (
                          <Text type="supporting">…</Text>
                        ) : qCounts[c.candidate_id] < 0 ? (
                          <Text type="supporting">Lỗi tải</Text>
                        ) : (
                          <Link href={`/runs/${run.id}/candidates/${c.candidate_id}#cau-hoi-phong-van`} className="text-accent hover:underline">
                            {qCounts[c.candidate_id] ? `${qCounts[c.candidate_id]} câu →` : "Không cần"}
                          </Link>
                        )}
                      </TableCell>
                      <TableCell>
                        <VStack gap={0.5} hAlign="start">
                          <Badge variant={PARSE_BADGE[c.parse_status]} label={PARSE_STATUS_LABEL[c.parse_status]} />
                          {c.parse_error && c.parse_status !== "parsed" ? (
                            <Text type="supporting" size="xsm">{PARSE_ERROR_LABEL[c.parse_error] ?? c.parse_error}</Text>
                          ) : null}
                          {c.parse_status !== "parsed" ? <Text type="supporting" size="xsm">Không đưa vào chấm điểm.</Text> : null}
                        </VStack>
                      </TableCell>
                      <TableCell>
                        {c.parse_warnings.length ? (
                          <HStack gap={1} wrap="wrap">
                            {c.parse_warnings.map((w) => (
                              <Badge key={w} variant="warning" label={WARNING_LABEL[w] ?? w} />
                            ))}
                          </HStack>
                        ) : (
                          <Text type="supporting">—</Text>
                        )}
                      </TableCell>
                      <TableCell>
                        <Text hasTabularNumbers>{c.page_count ?? "—"}</Text>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
          )}

          <Text type="supporting" size="xsm" as="p">
            Điểm do hệ thống tính theo công thức cố định và rubric đã khóa. Bấm mã ứng viên để xem bằng chứng từng tiêu chí, hoặc bấm cột “Câu hỏi PV” để xem câu hỏi phỏng vấn gợi ý. Cờ Must-have
            hiển thị riêng, không tự động loại ứng viên. AI không tự tuyển hay loại ai; Hiring Manager quyết định.
          </Text>
        </VStack>
      </Card>

      {!busy && run.candidates.some((c) => c.total_score !== null) ? <Comparison runId={run.id} /> : null}
    </VStack>
  );
}
