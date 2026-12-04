"use client";

import { useCallback, useEffect, useState } from "react";
import { Button, ErrorText } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";

type Coverage = { checked: number; unchecked: number };

/** How much of the pool the matching agent has looked at for a position, and a button for HR to check more.
 * Candidates not checked yet are not "not suitable": the agent simply has not looked at them (free quota). */
export function PoolCoverage({ jobId, open, onRequested }: { jobId: number; open: boolean; onRequested?: () => void }) {
  const { role } = useRole();
  const [cov, setCov] = useState<Coverage | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const load = useCallback(() => {
    api<Coverage>(`/api/jobs/${jobId}/pool-coverage`, role).then(setCov).catch(() => setCov(null));
  }, [jobId, role]);
  useEffect(load, [load]);
  useEffect(() => {
    if (!sent) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [sent, load]);

  if (!cov) return null;
  if (!cov.checked && !cov.unchecked) {
    return <p className="rounded-lg bg-background p-3 text-sm">Kho ứng viên chưa có ai có CV đã xử lý xong để xem cho vị trí này.</p>;
  }
  const more = async (limit: number) => {
    setBusy(true);
    setError(null);
    try {
      setCov(await api<Coverage>(`/api/jobs/${jobId}/rediscover`, role, { method: "POST", body: JSON.stringify({ limit }) }));
      setSent(true);
      onRequested?.();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-background p-3 text-sm">
      <p>
        Agent đã xem <b className="text-navy">{cov.checked}</b> ứng viên trong kho cho vị trí này.
        {cov.unchecked ? (
          <>
            {" "}
            Còn <b className="text-navy">{cov.unchecked}</b> người <b>chưa được xem</b> (chưa xem, không phải không phù hợp).
          </>
        ) : (
          " Đã xem hết kho."
        )}
        {sent ? <span className="text-muted"> Agent đang xem thêm; danh sách tự cập nhật.</span> : null}
      </p>
      {role === "hr" && open && cov.unchecked ? (
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" loading={busy} onClick={() => more(5)}>
            {`Xem thêm ${Math.min(5, cov.unchecked)} ứng viên`}
          </Button>
          {cov.unchecked > 5 ? (
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => more(20)}>
              {`Xem thêm ${Math.min(20, cov.unchecked)}`}
            </Button>
          ) : null}
        </div>
      ) : null}
      <ErrorText message={error} />
      {role === "hr" && open && cov.unchecked ? (
        <p className="w-full text-xs text-muted">Mỗi ứng viên tốn khoảng 1 lượt gọi Gemini để xem, thêm vài lượt nếu được đánh giá.</p>
      ) : null}
    </div>
  );
}
