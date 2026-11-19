"use client";

// Trial page for the Astryx design system (Meta, beta). Logic is unchanged; only presentation moved
// to Astryx components. Backup of the previous version: D:\RE-CRUIT-backup\frontend_truoc_astryx_20261117.
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Card } from "@astryxdesign/core/Card";
import { HStack } from "@astryxdesign/core/HStack";
import { Heading } from "@astryxdesign/core/Heading";
import { Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { Comparison } from "@/components/Comparison";
import { DecisionBadge } from "@/components/DecisionPanel";
import { Button as UiButton, ConfirmButton, ErrorText, Loading } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { candidateLabel, cleanFilename, useIdentities } from "@/lib/identity";
import { useRole } from "@/lib/role";
import {
  PARSE_ERROR_LABEL,
  PARSE_STATUS_LABEL,
  RUN_STATUS_LABEL,
  WARNING_LABEL,
  type Decision,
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
  const router = useRouter();
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [retrying, setRetrying] = useState(false);
  useEffect(() => {
    api<Record<string, Decision>>(`/api/runs/${id}/decisions`, role).then(setDecisions).catch(() => setDecisions({}));
  }, [id, role]);

  const deleteCandidate = async (cid: string) => {
    setError(null);
    try {
      await api(`/api/runs/${id}/candidates/${cid}`, role, { method: "DELETE" });
      load();
    } catch (e) {
      setError((e as ApiError).message);
    }
  };

  const retryFailed = async () => {
    setRetrying(true);
    setError(null);
    try {
      const r = await api<Run>(`/api/runs/${id}/retry-failed`, role, { method: "POST" });
      router.push(`/runs/${r.id}`);
    } catch (e) {
      setError((e as ApiError).message);
      setRetrying(false);
    }
  };

  // Names (HR and Hiring Manager). Refetched as candidates appear while the run is processing.
  const ids = useIdentities(id, run ? `${run.candidates.length}:${run.status}` : "");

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

  if (!run) return error ? <ErrorText message={error} /> : <Loading />;
  const busy = run.status === "pending" || run.status === "running";
  const parsed = run.candidates.filter((c) => c.parse_status === "parsed").length;
  const errorMessage = error ?? run.error_message;
  const unscored = run.candidates.filter((c) => c.parse_status === "parsed" && c.total_score === null).length;

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Link href={`/jobs/${run.job_id}#ung-vien`} className="text-sm text-muted hover:underline">
          ← Về vị trí tuyển dụng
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
      {!busy && unscored > 0 ? (
        <Banner
          status="warning"
          title={`${unscored} CV đọc được nhưng chưa chấm được`}
          description="Thường do Gemini quá tải hoặc hết lượt trong ngày. Có thể chấm lại riêng các CV này (tạo một lượt mới, cùng rubric, không cần tải lại file)."
          endContent={
            role === "hr" ? (
              <UiButton size="sm" onClick={retryFailed} loading={retrying}>
                {`Chấm lại ${unscored} CV bị lỗi`}
              </UiButton>
            ) : undefined
          }
          collapsible={false}
        />
      ) : null}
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
          </HStack>

          {run.candidates.length === 0 ? (
            <Text type="supporting">{busy ? "Đang xử lý…" : "Không có CV."}</Text>
          ) : (
            <Table density="balanced" dividers="rows" hasHover verticalAlign="top">
                <TableHeader>
                  <TableRow isHeaderRow>
                    <TableHeaderCell>Ứng viên</TableHeaderCell>
                    <TableHeaderCell>
                      <div className="text-right">Điểm</div>
                    </TableHeaderCell>
                    <TableHeaderCell>Cờ Must-have</TableHeaderCell>
                    <TableHeaderCell>Câu hỏi PV</TableHeaderCell>
                    <TableHeaderCell>Quyết định</TableHeaderCell>
                    <TableHeaderCell>Trạng thái đọc CV</TableHeaderCell>
                    <TableHeaderCell>Cảnh báo</TableHeaderCell>
                    <TableHeaderCell>Số trang</TableHeaderCell>
                    {role === "hr" && !busy ? <TableHeaderCell> </TableHeaderCell> : null}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {run.candidates.map((c) => (
                    <TableRow key={c.candidate_id}>
                      <TableCell>
                        <VStack gap={0.5}>
                          {c.parse_status === "parsed" ? (
                            <Link href={`/runs/${run.id}/candidates/${c.candidate_id}`} className="font-medium text-accent hover:underline">
                              {candidateLabel(ids[c.candidate_id], c.candidate_id)}
                            </Link>
                          ) : (
                            <span className="font-medium">{candidateLabel(ids[c.candidate_id], c.candidate_id)}</span>
                          )}
                          <Text type="supporting" size="xsm">
                            <span className="font-mono">{c.candidate_id}</span>
                            {ids[c.candidate_id]?.original_filename ? ` · ${cleanFilename(ids[c.candidate_id]?.original_filename)}` : ""}
                            {role === "hr" && ids[c.candidate_id]?.email ? ` · ${ids[c.candidate_id]?.email}` : ""}
                          </Text>
                        </VStack>
                      </TableCell>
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
                            {qCounts[c.candidate_id] ? `${qCounts[c.candidate_id]} câu →` : "Chưa có →"}
                          </Link>
                        )}
                      </TableCell>
                      <TableCell>
                        <DecisionBadge decision={decisions[c.candidate_id]} />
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
                      {role === "hr" && !busy ? (
                        <TableCell>
                          <ConfirmButton
                            variant="ghost"
                            actionVariant="destructive"
                            confirmTitle={`Xóa CV ${c.candidate_id}?`}
                            confirmText="Xóa vĩnh viễn file CV, thông tin cá nhân, kết quả chấm, câu hỏi và quyết định của ứng viên này. Các ứng viên khác giữ nguyên. Không thể hoàn tác."
                            confirmLabel="Xóa vĩnh viễn"
                            onConfirm={() => deleteCandidate(c.candidate_id)}
                          >
                            Xóa
                          </ConfirmButton>
                        </TableCell>
                      ) : null}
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

      {!busy && run.candidates.some((c) => c.total_score !== null) ? <Comparison runId={run.id} identities={ids} /> : null}
    </VStack>
  );
}
