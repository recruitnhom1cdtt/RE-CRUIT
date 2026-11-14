"use client";

import { useEffect, useState } from "react";
import { api, type Health } from "@/lib/api";
import { useRole } from "@/lib/role";

function Row({ label, ok, detail }: { label: string; ok: boolean; detail?: string | null }) {
  return (
    <li className="flex items-center justify-between border-b border-border py-2 last:border-0">
      <span>{label}</span>
      <span className={ok ? "text-green-600" : "text-amber-600"}>
        {ok ? "Sẵn sàng" : "Chưa cấu hình"}
        {detail ? <span className="ml-2 text-muted">({detail})</span> : null}
      </span>
    </li>
  );
}

export default function Home() {
  const { role } = useRole();
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Health>("/api/health", role)
      .then(setHealth)
      .catch(() => setError("Không kết nối được backend (http://localhost:8000)."));
  }, [role]);

  return (
    <div className="space-y-6">
      <section>
        <h1 className="text-2xl font-semibold">Sàng lọc CV dựa trên bằng chứng</h1>
        <p className="mt-1 text-muted">
          AI đề xuất – hệ thống kiểm chứng – con người quyết định. HR vận hành; Hiring Manager phê duyệt rubric và
          quyết định shortlist.
        </p>
      </section>

      <section className="rounded-lg border border-border bg-surface p-4">
        <h2 className="mb-2 font-medium">Trạng thái hệ thống</h2>
        {error ? <p className="text-red-600">{error}</p> : null}
        {health ? (
          <ul className="text-sm">
            <Row label="PostgreSQL" ok={health.database} />
            <Row label="pgvector" ok={!!health.pgvector} detail={health.pgvector} />
            <Row label="Gemini API" ok={health.gemini_configured} detail={health.gemini_model} />
            <Row label="Langfuse (tùy chọn)" ok={health.langfuse_configured} />
          </ul>
        ) : !error ? (
          <p className="text-sm text-muted">Đang kiểm tra…</p>
        ) : null}
      </section>
    </div>
  );
}
