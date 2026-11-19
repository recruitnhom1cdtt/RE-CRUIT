"use client";

/**
 * Access-code gate for the hosted deployment. Locally (no ACCESS_PASSWORD on the backend) the gate is
 * skipped automatically.
 */
import { useCallback, useEffect, useState } from "react";
import { Button, Card, ErrorText, Hint, Loading, inputClass } from "@/components/ui";
import { ACCESS_DENIED_EVENT, API_BASE, ApiError, api, getAccessKey, setAccessKey, type Health } from "@/lib/api";
import { useRole } from "@/lib/role";

type GateState = "checking" | "open" | "locked";

export function TrialShell({ children }: { children: React.ReactNode }) {
  const { role } = useRole();
  const [state, setState] = useState<GateState>("checking");
  const [pw, setPw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const verify = useCallback(async () => {
    try {
      await api("/api/jobs", role);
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
      setError("Mã truy cập chưa đúng.");
    }
  };

  if (state === "checking") return <Loading label="Đang kết nối…" />;

  if (state === "locked") {
    return (
      <div className="mx-auto max-w-md py-10">
        <Card title="Truy cập RE:CRUIT">
          <Hint>Nhập mã truy cập của đơn vị bạn.</Hint>
          <form onSubmit={submit} className="space-y-3">
            <input
              type="password"
              value={pw}
              onChange={(e) => setPw(e.target.value)}
              className={inputClass}
              aria-label="Mã truy cập"
              placeholder="Mã truy cập"
              autoFocus
            />
            <ErrorText message={error} />
            <Button onClick={() => submit()} disabled={!pw.trim()} loading={busy}>
              Vào hệ thống
            </Button>
          </form>
        </Card>
      </div>
    );
  }

  return <>{children}</>;
}
