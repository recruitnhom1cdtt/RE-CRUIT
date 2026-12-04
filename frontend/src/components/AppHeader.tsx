"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ROLE_HINT, ROLE_LABELS, type Role, useRole } from "@/lib/role";

/** Logo: orange tile with "R" + wordmark. */
export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className="flex items-center gap-2">
      <span className="brand-gradient flex h-9 w-9 items-center justify-center rounded-md text-lg font-extrabold text-white shadow-sm">
        R
      </span>
      <span className={`text-xl font-extrabold tracking-tight ${light ? "text-white" : "text-navy"}`}>
        RE<span className="text-orange">:</span>CRUIT
      </span>
    </span>
  );
}

export function AppHeader() {
  const { role, setRole } = useRole();
  const path = usePathname();
  const items = [
    { href: "/", label: "Tổng quan", active: path === "/" },
    { href: "/jobs", label: "Vị trí", active: path.startsWith("/jobs") || path.startsWith("/rubrics") || path.startsWith("/requisitions") },
    ...(role === "hr" ? [{ href: "/candidates", label: "Kho ứng viên", active: path.startsWith("/candidates") }] : []),
    { href: "/matches", label: "Đối sánh & đánh giá", active: path.startsWith("/matches") || path.startsWith("/runs") },
    ...(role === "hr" ? [{ href: "/contacts", label: "Liên hệ", active: path.startsWith("/contacts") }] : []),
    { href: "/workflows", label: "Workflow", active: path.startsWith("/workflows") },
  ];
  return (
    <header className="sticky top-0 z-30">
      {/* Top strip: principle of the product */}
      <div className="navy-gradient text-xs text-white/85">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-1.5">
          <span>
            AI đề xuất <span className="text-amber">·</span> Hệ thống kiểm chứng <span className="text-amber">·</span> Con người quyết định
          </span>
          <span className="hidden sm:inline">Agent tự làm việc thường lệ, con người quyết định ở các bước then chốt</span>
        </div>
      </div>
      <div className="border-b border-border bg-surface/95 shadow-[0_6px_20px_-12px_rgba(11,42,143,0.25)] backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-2.5">
          <Link href="/" aria-label="RE:CRUIT – Trang chủ">
            <Logo />
          </Link>
          <nav className="order-3 flex w-full flex-wrap items-center gap-x-5 gap-y-1 lg:order-none lg:w-auto" aria-label="Điều hướng chính">
            {items.map((it) => (
              <Link
                key={it.href}
                href={it.href}
                className={`relative py-1.5 text-sm font-semibold transition-colors ${
                  it.active ? "text-navy" : "text-muted hover:text-navy"
                }`}
              >
                {it.label}
                {it.active ? <span className="absolute -bottom-0.5 left-0 h-[3px] w-full rounded bg-navy" /> : null}
              </Link>
            ))}
          </nav>
          <label className="flex items-center gap-2 text-sm" title={ROLE_HINT[role]}>
            <span className="hidden text-muted md:inline">Vai trò:</span>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
              className="brand-gradient cursor-pointer rounded-md border-0 px-3 py-2 text-sm font-semibold text-white shadow-sm outline-none"
              aria-label="Chọn vai trò (mô phỏng)"
            >
              {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
                <option key={r} value={r} className="text-foreground">
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
    </header>
  );
}

export function AppFooter() {
  return (
    <footer className="navy-gradient mt-12 text-white">
      <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-4 px-4 py-7 sm:flex-row sm:items-center">
        <div className="space-y-2">
          <Logo light />
          <p className="text-sm text-white/75">Nền tảng điều phối tuyển dụng bằng AI Agent: đối sánh và đánh giá ứng viên dựa trên bằng chứng.</p>
        </div>
        <p className="text-xs text-white/60">RE:CRUIT · Chuyên đề thực tế – Hệ thống thông tin quản lý · 2026</p>
      </div>
    </footer>
  );
}
