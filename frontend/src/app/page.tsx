"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge } from "@astryxdesign/core/Badge";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { Card, ErrorText, PageHeader } from "@/components/ui";
import { api, type Health } from "@/lib/api";
import { ROLE_HINT, ROLE_LABELS, useRole } from "@/lib/role";

const STEPS: { who: string; text: string }[] = [
  { who: "HR", text: "Tải JD đã thống nhất lên hệ thống, bấm “Phân tích JD”. AI đề xuất bộ tiêu chí chấm (rubric)." },
  { who: "HR", text: "Rà soát rubric: sửa tiêu chí, mức ưu tiên, trọng số; lưu rồi đánh dấu đã rà soát." },
  { who: "Hiring Manager", text: "Kiểm tra yêu cầu chuyên môn, phê duyệt và khóa rubric. Rubric đã khóa không sửa được." },
  { who: "HR", text: "Tải tối đa 10 CV và bắt đầu sàng lọc. Thông tin cá nhân được tách riêng trước khi gửi cho AI." },
  { who: "Hiring Manager", text: "Mở tab “Ứng viên” của vị trí: xem điểm, bằng chứng từng tiêu chí, biểu đồ so sánh và câu hỏi phỏng vấn gợi ý, rồi quyết định shortlist." },
];

function Row({ label, ok, detail, optional }: { label: string; ok: boolean; detail?: string | null; optional?: boolean }) {
  return (
    <li className="flex items-center justify-between gap-3 border-b border-border py-2 last:border-0">
      <span>{label}</span>
      <span className="flex items-center gap-2">
        {detail ? <span className="text-muted">{detail}</span> : null}
        <Badge variant={ok ? "success" : optional ? "neutral" : "warning"} label={ok ? "Sẵn sàng" : optional ? "Không bật" : "Chưa sẵn sàng"} />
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
      .then((h) => {
        setHealth(h);
        setError(null);
      })
      .catch(() => setError("Không kết nối được máy chủ (backend). Hãy bật lại backend và cơ sở dữ liệu rồi tải lại trang."));
  }, [role]);

  return (
    <VStack gap={6}>
      <PageHeader
        title="Sàng lọc CV dựa trên bằng chứng"
        subtitle="AI đề xuất, hệ thống kiểm chứng, con người quyết định. HR vận hành; Hiring Manager phê duyệt rubric và quyết định shortlist."
      />

      <ErrorText message={error} />

      <Card
        title="Quy trình sử dụng"
        actions={
          <Link
            href="/jobs"
            className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white hover:opacity-90"
          >
            Bắt đầu: mở Vị trí tuyển dụng
          </Link>
        }
      >
        <ol className="space-y-2">
          {STEPS.map((s, i) => (
            <li key={i} className="flex gap-3 text-sm">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent/10 text-xs font-semibold text-accent">
                {i + 1}
              </span>
              <span>
                <b>{s.who}:</b> {s.text}
              </span>
            </li>
          ))}
        </ol>
        <Text type="supporting" size="sm" as="p">
          Bạn đang ở vai trò <b>{ROLE_LABELS[role]}</b>: {ROLE_HINT[role]} Đổi vai trò ở góc trên bên phải.
        </Text>
      </Card>

      <div id="file-mau" className="scroll-mt-4">
        <Card title="File mẫu để dùng thử">
          <Text type="supporting" size="sm" as="p">
            Một JD thực tập sinh Business Analyst và 5 CV mẫu (thông tin cá nhân giả). Tải về máy, rồi làm theo 5 bước ở trên. Không dùng CV thật
            của bất kỳ ai.
          </Text>
          <ul className="flex flex-wrap gap-2 text-sm">
            {[
              ["JD_BA_thuc_tap.docx", "JD – BA thực tập"],
              ["CV_01.pdf", "CV 01"],
              ["CV_02.pdf", "CV 02"],
              ["CV_03.pdf", "CV 03"],
              ["CV_04.pdf", "CV 04"],
              ["CV_05.pdf", "CV 05"],
            ].map(([file, label]) => (
              <li key={file}>
                <a href={`/mau/ba-thuc-tap/${file}`} download className="inline-block rounded-md border border-border px-3 py-1.5 hover:bg-background">
                  ⬇ {label}
                </a>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="Trạng thái hệ thống">
        {health ? (
          <ul className="text-sm">
            <Row label="Cơ sở dữ liệu (PostgreSQL)" ok={health.database} />
            <Row label="Tìm kiếm ngữ nghĩa (pgvector)" ok={!!health.pgvector} detail={health.pgvector} />
            <Row label="AI (Gemini API)" ok={health.gemini_configured} detail={health.gemini_model} />
            <Row label="Theo dõi vận hành (Langfuse, tùy chọn)" ok={health.langfuse_configured} optional />
          </ul>
        ) : !error ? (
          <Text type="supporting">Đang kiểm tra…</Text>
        ) : null}
      </Card>
    </VStack>
  );
}
