"use client";

import { useEffect, useState } from "react";
import { VStack } from "@astryxdesign/core/VStack";
import { Button, Card, ErrorText, Hint, Loading, PageHeader } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { ROLE_LABELS, type Role, useRole } from "@/lib/role";

type Item = { id: number; created_at: string; role: string; page: string; rating: number | null; message: string };

function downloadCsv(items: Item[]) {
  const esc = (v: string | number | null) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const rows = [["Mã", "Thời gian", "Vai trò", "Trang", "Mức hài lòng (1–5)", "Nội dung"],
    ...items.map((f) => [f.id, new Date(f.created_at).toLocaleString("vi-VN"), ROLE_LABELS[f.role as Role] ?? f.role, f.page, f.rating, f.message])];
  const csv = "﻿" + rows.map((r) => r.map(esc).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "gop-y-recruit.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export default function FeedbackPage() {
  const { role } = useRole();
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Item[]>("/api/feedback", role).then(setItems).catch((e: ApiError) => setError(e.message));
  }, [role]);

  if (!items) return error ? <ErrorText message={error} /> : <Loading />;
  const rated = items.filter((f) => f.rating !== null);
  const avg = rated.length ? (rated.reduce((s, f) => s + (f.rating ?? 0), 0) / rated.length).toFixed(1) : "–";

  return (
    <VStack gap={6}>
      <PageHeader
        title="Góp ý từ người dùng thử"
        subtitle={`${items.length} góp ý · mức hài lòng trung bình ${avg}/5 (${rated.length} lượt chấm)`}
      />
      <Card
        title="Danh sách góp ý"
        actions={
          items.length ? (
            <Button variant="secondary" size="sm" onClick={() => downloadCsv(items)}>
              Xuất CSV
            </Button>
          ) : undefined
        }
      >
        {items.length === 0 ? (
          <Hint>Chưa có góp ý nào. Người dùng thử bấm nút “Góp ý” ở góc phải dưới màn hình để gửi.</Hint>
        ) : (
          <ul className="divide-y divide-border text-sm">
            {items.map((f) => (
              <li key={f.id} className="py-3">
                <div className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
                  <span>{new Date(f.created_at).toLocaleString("vi-VN")}</span>
                  <span>{ROLE_LABELS[f.role as Role] ?? f.role}</span>
                  <span className="font-mono">{f.page}</span>
                  {f.rating ? <span>Hài lòng: {f.rating}/5</span> : null}
                </div>
                <p className="mt-1 whitespace-pre-wrap">{f.message}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </VStack>
  );
}
