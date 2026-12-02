"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { VStack } from "@astryxdesign/core/VStack";
import { Button, Card, ConfirmButton, ErrorText, Hint, Loading, PageHeader, fileInputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { InboxItem, InboxStatus, JobSummary } from "@/lib/types";

const TABS: { key: InboxStatus | "all"; label: string }[] = [
  { key: "needs_review", label: "Cần HR xem" },
  { key: "screened", label: "Đã sàng lọc" },
  { key: "talent_pool", label: "Kho ứng viên" },
  { key: "processing", label: "Đang xử lý" },
  { key: "all", label: "Tất cả" },
];
const STATUS_BADGE: Record<InboxStatus, "success" | "warning" | "info" | "neutral" | "error"> = {
  processing: "info",
  screened: "success",
  needs_review: "warning",
  talent_pool: "neutral",
  duplicate: "neutral",
  failed: "error",
  dismissed: "neutral",
};
const FIT = { good: { label: "Phù hợp rõ", variant: "success" }, partial: { label: "Phù hợp một phần", variant: "warning" } } as const;

/** HR-only general CV inbox: upload any CVs, the intake agent finds the position(s) and, when the fit is clear,
 * screens them against the locked rubric. Everything unclear waits here for HR. */
export default function InboxPage() {
  const { role } = useRole();
  const [items, setItems] = useState<InboxItem[] | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [tab, setTab] = useState<InboxStatus | "all">("needs_review");
  const [files, setFiles] = useState<File[]>([]);
  const [autonomy, setAutonomy] = useState<"auto" | "suggest">("auto");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t && TABS.some((x) => x.key === t)) setTab(t as InboxStatus | "all");
  }, []);

  const load = useCallback(() => {
    if (role !== "hr") return;
    api<InboxItem[]>("/api/inbox", role).then(setItems).catch((e: ApiError) => setError(e.message));
    api<JobSummary[]>("/api/jobs", role).then(setJobs).catch(() => setJobs([]));
  }, [role]);
  useEffect(load, [load]);

  const processing = (items ?? []).some((i) => i.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [processing, load]);

  if (role !== "hr") {
    return (
      <VStack gap={4}>
        <PageHeader title="Hộp CV chung" />
        <Hint>Chỉ HR xem được hộp CV chung (CV chứa thông tin cá nhân của ứng viên). Đổi vai trò sang HR ở góc trên bên phải.</Hint>
      </VStack>
    );
  }

  const upload = async () => {
    if (!files.length) return;
    setBusy(true);
    setError(null);
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("autonomy", autonomy);
    try {
      await api("/api/inbox", role, { method: "POST", body: form });
      setFiles([]);
      setTab("processing");
      load();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const openJobs = jobs.filter((j) => j.latest_rubric?.status === "approved_locked");
  const all = items ?? [];
  const shown = tab === "all" ? all : all.filter((i) => i.status === tab);
  const count = (k: InboxStatus) => all.filter((i) => i.status === k).length;

  return (
    <VStack gap={6}>
      <PageHeader
        title="Hộp CV chung"
        subtitle="Tải CV mà không cần chọn vị trí. Agent tìm vị trí phù hợp trong các vị trí đang mở (rubric đã khóa)."
      />

      <Card title="Tải CV vào hộp chung">
        <Hint>
          PDF hoặc DOCX, tối đa 20 file mỗi lần. Agent tách thông tin cá nhân trước khi gửi cho AI. Mỗi CV tốn khoảng 1–2 lượt gọi Gemini để
          tìm vị trí, cộng thêm lượt chấm nếu được sàng lọc.
        </Hint>
        <input
          type="file"
          multiple
          accept=".pdf,.docx"
          aria-label="Chọn các file CV"
          className={fileInputClass}
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        />
        <fieldset className="space-y-1 text-sm">
          <legend className="font-medium">Agent được làm đến đâu?</legend>
          <label className="flex items-start gap-2">
            <input type="radio" checked={autonomy === "auto"} onChange={() => setAutonomy("auto")} className="mt-1" />
            <span>
              <b>Tự sàng lọc khi phù hợp rõ</b> – CV khớp rõ (có trích dẫn kiểm chứng được) sẽ được chấm ngay theo rubric đã khóa, tối đa 2
              vị trí. Các trường hợp khác chờ HR.
            </span>
          </label>
          <label className="flex items-start gap-2">
            <input type="radio" checked={autonomy === "suggest"} onChange={() => setAutonomy("suggest")} className="mt-1" />
            <span>
              <b>Chỉ gợi ý</b> – agent chỉ đề xuất vị trí, HR bấm sàng lọc.
            </span>
          </label>
        </fieldset>
        {!openJobs.length ? <Hint>Hiện chưa có vị trí nào đã khóa rubric: mọi CV sẽ vào kho ứng viên.</Hint> : null}
        <ErrorText message={error} />
        <div>
          <Button onClick={upload} disabled={!files.length} loading={busy}>
            {files.length ? `Gửi ${files.length} CV cho agent` : "Gửi CV cho agent"}
          </Button>
        </div>
      </Card>

      <div className="flex flex-wrap gap-2" role="tablist">
        {TABS.map((t) => (
          <Button key={t.key} size="sm" variant={tab === t.key ? "primary" : "secondary"} onClick={() => setTab(t.key)}>
            {`${t.label} (${t.key === "all" ? all.length : count(t.key)})`}
          </Button>
        ))}
      </div>

      {!items ? (
        <Loading />
      ) : shown.length === 0 ? (
        <Hint>Không có CV nào ở mục này.</Hint>
      ) : (
        <div className="space-y-3">
          {shown.map((it) => (
            <InboxCard key={it.id} item={it} openJobs={openJobs} onChanged={load} />
          ))}
        </div>
      )}
    </VStack>
  );
}

function InboxCard({ item, openJobs, onChanged }: { item: InboxItem; openJobs: JobSummary[]; onChanged: () => void }) {
  const { role } = useRole();
  const [picked, setPicked] = useState<number[]>(() => item.matches.map((m) => m.job_id).slice(0, 2));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canAct = item.status === "needs_review" || item.status === "talent_pool";

  const screen = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/inbox/${item.id}/screen`, role, { method: "POST", body: JSON.stringify({ job_ids: picked }) });
      onChanged();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };
  const setStatus = async (status: "talent_pool" | "dismissed") => {
    setError(null);
    try {
      await api(`/api/inbox/${item.id}/status`, role, { method: "POST", body: JSON.stringify({ status }) });
      onChanged();
    } catch (e) {
      setError((e as ApiError).message);
    }
  };
  const toggle = (id: number) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <Card
      title={item.original_filename ?? `CV #${item.id}`}
      actions={<Badge variant={STATUS_BADGE[item.status]} label={item.status_label} />}
    >
      {item.reason ? <p className="text-sm">{item.reason}</p> : null}
      {item.injection_suspected ? (
        <p className="text-sm text-red-700 dark:text-red-300">CV có đoạn giống lệnh gửi cho AI. HR cần đọc CV gốc trước khi sàng lọc.</p>
      ) : null}
      {item.summary ? <p className="text-sm text-muted">Tóm tắt hồ sơ: {item.summary}</p> : null}

      {item.matches.length ? (
        <div className="space-y-2">
          <p className="text-sm font-medium">Vị trí agent đề xuất</p>
          {item.matches.map((m) => (
            <div key={m.job_id} className="rounded-md border border-border p-2 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Link href={`/jobs/${m.job_id}`} className="font-medium underline">
                  {m.title}
                </Link>
                <Badge variant={FIT[m.fit].variant} label={FIT[m.fit].label} />
              </div>
              <p>{m.reason}</p>
              {m.quotes.map((q, i) => (
                <blockquote key={i} className="mt-1 border-l-2 border-border pl-2 text-xs italic text-muted">
                  “{q.quote}”
                </blockquote>
              ))}
            </div>
          ))}
        </div>
      ) : null}

      {item.suggested.length ? (
        <p className="text-sm">
          <b>Vị trí mới mở phù hợp với CV này:</b>{" "}
          {item.suggested.map((s, i) => (
            <span key={s.job_id}>
              {i ? ", " : ""}
              <Link href={`/jobs/${s.job_id}`} className="underline">
                {s.title}
              </Link>
            </span>
          ))}
          . HR nên liên hệ ứng viên hỏi có muốn ứng tuyển không trước khi sàng lọc.
        </p>
      ) : null}

      {item.ranking.length ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">Độ gần với các vị trí đang mở ({item.similarity_method === "embedding" ? "vector ngữ nghĩa" : "từ khóa"})</summary>
          <ul className="mt-1 space-y-1">
            {item.ranking.map((r) => (
              <li key={r.job_id} className="flex items-center gap-2">
                <span className="w-56 truncate">{r.title}</span>
                <span className="h-2 flex-1 rounded bg-border">
                  <span className="block h-2 rounded bg-blue-500" style={{ width: `${Math.max(2, Math.round(r.similarity * 100))}%` }} />
                </span>
                <span className="w-10 text-right text-xs">{r.similarity.toFixed(2)}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {item.notes.length ? (
        <ul className="list-disc pl-5 text-xs text-muted">
          {item.notes.map((n, i) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      ) : null}

      {item.run_ids.length ? (
        <p className="text-sm">
          Kết quả sàng lọc:{" "}
          {item.run_ids.map((r, i) => (
            <span key={r}>
              {i ? ", " : ""}
              <Link href={`/runs/${r}`} className="underline">
                lượt #{r}
              </Link>
            </span>
          ))}
        </p>
      ) : null}

      {canAct ? (
        <div className="space-y-2 border-t border-border pt-2">
          {openJobs.length ? (
            <>
              <p className="text-sm font-medium">HR chọn vị trí để sàng lọc</p>
              <div className="flex flex-wrap gap-3 text-sm">
                {openJobs.map((j) => (
                  <label key={j.id} className="flex items-center gap-1">
                    <input type="checkbox" checked={picked.includes(j.id)} onChange={() => toggle(j.id)} />
                    {j.display_title ?? j.title}
                  </label>
                ))}
              </div>
            </>
          ) : (
            <Hint>Chưa có vị trí nào đã khóa rubric để sàng lọc.</Hint>
          )}
          <ErrorText message={error} />
          <div className="flex flex-wrap gap-2">
            <ConfirmButton
              disabled={!picked.length}
              loading={busy}
              confirmTitle="Sàng lọc CV này?"
              confirmText={`CV sẽ được chấm theo rubric đã khóa của ${picked.length} vị trí. Mỗi vị trí tốn khoảng 2–6 lượt gọi Gemini.`}
              confirmLabel="Sàng lọc"
              onConfirm={screen}
            >
              Sàng lọc cho vị trí đã chọn
            </ConfirmButton>
            {item.status === "needs_review" ? (
              <Button variant="secondary" onClick={() => setStatus("talent_pool")}>
                Đưa vào kho ứng viên
              </Button>
            ) : null}
            <Button variant="ghost" onClick={() => setStatus("dismissed")}>
              Bỏ qua
            </Button>
          </div>
        </div>
      ) : null}
    </Card>
  );
}
