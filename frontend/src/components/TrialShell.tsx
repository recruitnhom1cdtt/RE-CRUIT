"use client";

/**
 * Hosted-trial wrapper: shared password gate, "sample data only" banner and the feedback button.
 * Locally (no ACCESS_PASSWORD on the backend) the gate and banner are skipped automatically.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button, Card, ErrorText, Hint, Loading, inputClass } from "@/components/ui";
import { ACCESS_DENIED_EVENT, API_BASE, ApiError, api, getAccessKey, setAccessKey, type Health } from "@/lib/api";
import { useRole } from "@/lib/role";

type GateState = "checking" | "open" | "locked";

export function TrialShell({ children }: { children: React.ReactNode }) {
  const { role } = useRole();
  const [state, setState] = useState<GateState>("checking");
  const [trial, setTrial] = useState(false);
  const [pw, setPw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const verify = useCallback(async () => {
    try {
      await api("/api/feedback", role);
      setState("open");
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.code === "access_denied") {
        setState("locked");
        return false;
      }
      setState("open"); // other errors (backend down…) are shown by the pages themselves
      return true;
    }
  }, [role]);

  useEffect(() => {
    fetch(`${API_BASE}/api/health`)
      .then((r) => r.json() as Promise<Health>)
      .then((h) => {
        setTrial(!!h.access_required);
        if (!h.access_required) setState("open");
        else if (!getAccessKey()) setState("locked");
        else verify();
      })
      .catch(() => setState("open"));
  }, [verify]);

  useEffect(() => {
    const onDenied = () => setState("locked");
    window.addEventListener(ACCESS_DENIED_EVENT, onDenied);
    return () => window.removeEventListener(ACCESS_DENIED_EVENT, onDenied);
  }, []);

  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!pw.trim()) return;
    setBusy(true);
    setError(null);
    setAccessKey(pw.trim());
    const ok = await verify();
    setBusy(false);
    if (!ok) {
      setAccessKey(null);
      setError("Mật khẩu chưa đúng. Hỏi lại người đã gửi link cho bạn.");
    }
  };

  if (state === "checking") return <Loading label="Đang kết nối…" />;

  if (state === "locked") {
    return (
      <div className="mx-auto max-w-md py-10">
        <Card title="Bản dùng thử RE:CRUIT">
          <Hint>Nhập mật khẩu dùng thử mà nhóm đã gửi cho bạn.</Hint>
          <form onSubmit={submit} className="space-y-3">
            <input
              type="password"
              value={pw}
              onChange={(e) => setPw(e.target.value)}
              className={inputClass}
              aria-label="Mật khẩu dùng thử"
              placeholder="Mật khẩu dùng thử"
              autoFocus
            />
            <ErrorText message={error} />
            <Button onClick={() => submit()} disabled={!pw.trim()} loading={busy}>
              Vào dùng thử
            </Button>
          </form>
        </Card>
      </div>
    );
  }

  return (
    <>
      {trial ? (
        <div className="mb-6">
          <Banner
            status="warning"
            title="Bản dùng thử"
            description={
              <>
                Chỉ dùng JD và CV mẫu (tải ở <Link href="/#file-mau" className="underline">trang chủ</Link>), không tải CV thật của bất kỳ ai. Dữ liệu
                có thể bị xóa bất cứ lúc nào. Mỗi ngày chỉ có số lượt AI giới hạn, nên hãy thử 2–3 CV mỗi lần.
              </>
            }
            collapsible={false}
          />
        </div>
      ) : null}
      {children}
      <FeedbackButton />
    </>
  );
}

function FeedbackButton() {
  const { role } = useRole();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [rating, setRating] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      await api("/api/feedback", role, { method: "POST", body: JSON.stringify({ page: path, rating, message: msg.trim() }) });
      setSent(true);
      setMsg("");
      setRating(null);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed bottom-4 right-4 z-40 flex flex-col items-end gap-2">
      {open ? (
        <div className="w-80 max-w-[calc(100vw-2rem)] rounded-lg border border-border bg-surface p-4 shadow-lg">
          {sent ? (
            <div className="space-y-3 text-sm">
              <p>Cảm ơn bạn đã góp ý!</p>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={() => setSent(false)}>
                  Góp ý thêm
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
                  Đóng
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-3 text-sm">
              <p className="font-medium">Góp ý cho trang này</p>
              <div className="flex items-center gap-1" role="radiogroup" aria-label="Mức hài lòng">
                <span className="mr-1 text-xs text-muted">Mức hài lòng:</span>
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    role="radio"
                    aria-checked={rating === n}
                    onClick={() => setRating(rating === n ? null : n)}
                    className={`h-7 w-7 rounded-md border text-sm ${rating !== null && n <= rating ? "border-accent bg-accent text-white" : "border-border"}`}
                  >
                    {n}
                  </button>
                ))}
              </div>
              <textarea
                className={inputClass}
                rows={4}
                maxLength={2000}
                value={msg}
                onChange={(e) => setMsg(e.target.value)}
                placeholder="Chỗ nào khó hiểu, sai hoặc nên thêm? Đừng ghi thông tin cá nhân."
                aria-label="Nội dung góp ý"
              />
              <ErrorText message={error} />
              <div className="flex gap-2">
                <Button size="sm" onClick={send} disabled={msg.trim().length < 3} loading={busy}>
                  Gửi góp ý
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
                  Hủy
                </Button>
              </div>
              <p className="text-xs text-muted">
                Góp ý ghi kèm trang đang xem và vai trò. <Link href="/gop-y" className="underline">Xem các góp ý</Link>
              </p>
            </div>
          )}
        </div>
      ) : null}
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="rounded-full bg-accent px-4 py-2 text-sm font-medium text-white shadow-lg hover:opacity-90"
      >
        {open ? "Đóng góp ý" : "Góp ý"}
      </button>
    </div>
  );
}
