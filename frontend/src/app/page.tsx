"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorText } from "@/components/ui";
import { api, type Health } from "@/lib/api";
import { ROLE_HINT, ROLE_LABELS, useRole } from "@/lib/role";

const STEPS: { who: string; title: string; text: string }[] = [
  { who: "Hiring Manager + agent", title: "JD và rubric nháp", text: "Hiring Manager nêu nhu cầu tuyển; JD Agent soạn JD rồi đề xuất bộ tiêu chí chấm (rubric). Đã có JD thì HR tải lên." },
  { who: "HR", title: "HR rà soát", text: "Đọc JD và rubric nháp, sửa tiêu chí, mức ưu tiên, trọng số; đánh dấu đã rà soát." },
  { who: "Hiring Manager", title: "Duyệt và khóa rubric", text: "Kiểm tra yêu cầu chuyên môn rồi khóa. Rubric đã khóa không sửa được; vị trí bắt đầu nhận CV." },
  { who: "Agent + HR", title: "Nhận và sàng lọc CV", text: "Tải CV cho vị trí, hoặc thả vào Hộp CV chung để agent tự xếp vị trí và chấm khi phù hợp rõ." },
  { who: "HR + Hiring Manager", title: "Quyết định, phỏng vấn", text: "Xem điểm, bằng chứng, Skill Gap; ghi quyết định; dùng câu hỏi phỏng vấn agent gợi ý." },
];

const AGENTS: { name: string; text: string }[] = [
  { name: "JD Agent", text: "Soạn JD từ yêu cầu tuyển dụng, giữ đúng yêu cầu bắt buộc của Hiring Manager, loại yêu cầu phân biệt đối xử, rồi đề xuất rubric." },
  { name: "Agent nhận CV", text: "Đọc PDF/DOCX, tách thông tin cá nhân, tìm vị trí phù hợp; chỉ tự sàng lọc khi phù hợp rõ, còn lại chờ HR." },
  { name: "Đánh giá & kiểm chứng", text: "Gán 1 trong 4 trạng thái kèm trích dẫn; kiểm chứng 2 lớp; điểm do Python tính." },
  { name: "Trợ lý tuyển dụng", text: "Bảng so sánh, biểu đồ Radar, câu hỏi phỏng vấn kèm dấu hiệu câu trả lời tốt." },
];

const STATS: { value: string; label: string }[] = [
  { value: "97,1%", label: "trích dẫn AI đưa ra có thật trong CV" },
  { value: "84,5%", label: "trạng thái khớp nhãn của 2 người gán độc lập" },
  { value: "90%", label: "tiêu chí giữ nguyên khi chấm lặp 3 lần" },
  { value: "4", label: "agent AI trong một quy trình có người duyệt" },
];

function SectionTitle({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className={`grid items-start gap-3 ${children ? "md:grid-cols-2 md:gap-10" : ""}`}>
      <div className="flex items-start gap-4">
        <span className="brand-dash mt-4" />
        <h2 className="text-2xl font-extrabold leading-tight text-navy sm:text-3xl">{title}</h2>
      </div>
      {children ? <p className="text-sm leading-relaxed text-muted md:pt-2">{children}</p> : null}
    </div>
  );
}

function Check() {
  return (
    <svg viewBox="0 0 20 20" className="h-4 w-4 shrink-0 text-emerald-500" fill="currentColor" aria-hidden>
      <path d="M8.2 13.6 4.6 10l-1.2 1.2 4.8 4.8 9-9-1.2-1.2z" />
    </svg>
  );
}

/** Illustrative card in the hero: what one assessed criterion looks like. */
function EvidencePreview() {
  return (
    <div className="w-full max-w-sm rotate-[-1.5deg] rounded-xl bg-white p-5 text-foreground shadow-2xl">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-muted">Tiêu chí C03 · Must-have</span>
        <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">Đáp ứng</span>
      </div>
      <p className="mt-2 font-bold text-navy">Phân tích và mô hình hóa quy trình</p>
      <blockquote className="mt-3 border-l-4 border-orange bg-orange/5 px-3 py-2 text-sm italic text-foreground/90">
        “Vẽ sơ đồ BPMN cho quy trình nghỉ phép trong đồ án môn học…”
      </blockquote>
      <ul className="mt-3 space-y-1 text-xs text-muted">
        <li className="flex items-center gap-1.5">
          <Check /> Trích dẫn có thật trong CV
        </li>
        <li className="flex items-center gap-1.5">
          <Check /> Hỗ trợ đúng tiêu chí
        </li>
      </ul>
      <div className="mt-4 flex items-end justify-between border-t border-border pt-3">
        <span className="text-xs text-muted">Điểm do Python tính</span>
        <span className="text-2xl font-extrabold text-navy">87,5</span>
      </div>
    </div>
  );
}

export default function Home() {
  const { role } = useRole();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Health>("/api/health", role)
      .then(() => setError(null))
      .catch(() => setError("Không kết nối được máy chủ (backend). Hãy bật lại backend và cơ sở dữ liệu rồi tải lại trang."));
  }, [role]);

  return (
    <div className="space-y-16">
      {/* HERO */}
      <section className="relative">
        <div className="navy-gradient relative overflow-hidden rounded-2xl shadow-xl">
          <div className="grid md:grid-cols-[1.15fr_1fr]">
            <div className="brand-gradient relative z-10 px-6 py-10 sm:px-10 sm:py-14 md:[clip-path:polygon(0_0,100%_0,86%_100%,0_100%)] md:pr-20">
              <p className="text-sm font-semibold uppercase tracking-widest text-white/85">AI Agent hỗ trợ HR</p>
              <h1 className="mt-3 text-3xl font-extrabold leading-tight text-white drop-shadow-sm sm:text-4xl lg:text-5xl">
                Sàng lọc CV dựa trên bằng chứng có thể kiểm chứng
              </h1>
              <p className="mt-4 max-w-lg text-base text-white/90">
                Mỗi kết luận kèm trích dẫn nguyên văn từ CV và được kiểm tra tự động. Điểm do Python tính theo rubric đã khóa. Quyết định luôn thuộc về con người.
              </p>
              <div className="mt-7 flex flex-wrap items-center gap-4">
                <Link href="/work" className="skew-btn navy-gradient px-6 py-3 text-sm text-white shadow-lg">
                  <span>Bắt đầu: xem việc cần làm →</span>
                </Link>
                <a href="#quy-trinh" className="skew-btn bg-white/95 px-5 py-3 text-sm text-navy shadow">
                  <span>Xem quy trình</span>
                </a>
              </div>
            </div>
            <div className="flex items-center justify-center px-6 py-10 md:py-14">
              <EvidencePreview />
            </div>
          </div>
        </div>

        {/* Stats bar overlapping the hero */}
        <div className="relative z-20 mx-3 -mt-8 grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-border shadow-lg sm:mx-8 lg:grid-cols-4">
          {STATS.map((s) => (
            <div key={s.label} className="bg-surface px-5 py-4">
              <p className="text-2xl font-extrabold text-navy sm:text-3xl">
                {s.value}
              </p>
              <p className="mt-1 text-sm leading-snug text-muted">{s.label}</p>
            </div>
          ))}
        </div>
      </section>

      <ErrorText message={error} />

      {/* WORKFLOW */}
      <section id="quy-trinh" className="scroll-mt-28 space-y-8">
        <SectionTitle title="Một vị trí, 5 bước, con người duyệt ở các bước then chốt">
          Bạn đang ở vai trò <b className="text-navy">{ROLE_LABELS[role]}</b>: {ROLE_HINT[role]} Đổi vai trò ở góc trên bên phải.
        </SectionTitle>
        <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {STEPS.map((s, i) => (
            <li key={i} className="group flex flex-col overflow-hidden rounded-xl bg-surface shadow-sm ring-1 ring-border transition hover:-translate-y-1 hover:shadow-lg">
              <div className="flex-1 space-y-2 p-5">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-navy text-lg font-extrabold text-white">{i + 1}</span>
                <p className="text-base font-bold text-navy">{s.title}</p>
                <p className="text-sm leading-relaxed text-muted">{s.text}</p>
              </div>
              <div className="brand-gradient px-5 py-2 text-center text-sm font-bold text-white">{s.who}</div>
            </li>
          ))}
        </ol>
        <div className="flex justify-center">
          <Link href="/requisitions/new" className="skew-btn brand-gradient px-7 py-3 text-sm text-white shadow-md">
            <span>Mở vị trí mới →</span>
          </Link>
        </div>
      </section>

      {/* AGENTS */}
      <section className="relative -mx-4 bg-[#eef2f9] px-4 py-14 sm:rounded-2xl">
        <div className="grid items-center gap-10 lg:grid-cols-[1fr_1.3fr]">
          <div className="navy-gradient relative rounded-2xl p-8 text-white shadow-xl">
            <p className="text-5xl font-extrabold text-amber">4</p>
            <p className="mt-2 text-xl font-bold text-white">agent AI trong một workflow LangGraph</p>
            <p className="mt-3 text-sm text-white/80">
              Agent tự làm các bước thường lệ và chỉ dừng ở các cổng duyệt: HR rà soát, Hiring Manager khóa rubric, con người quyết định ứng viên. Mọi bằng chứng phải qua bộ kiểm chứng trước khi được tính điểm.
            </p>
          </div>
          <div className="space-y-6">
            <SectionTitle title="Mỗi agent một việc, có kiểm soát" />
            <ul className="grid gap-4 sm:grid-cols-2">
              {AGENTS.map((a, i) => (
                <li key={a.name} className="rounded-xl bg-surface p-5 shadow-sm ring-1 ring-border">
                  <p className="text-xs font-bold uppercase tracking-wider text-orange">Agent {i + 1}</p>
                  <p className="mt-1 font-bold text-navy">{a.name}</p>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted">{a.text}</p>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

    </div>
  );
}
