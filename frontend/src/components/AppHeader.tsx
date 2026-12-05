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
  // One menu item per task group of the hiring flow. Review queues, logs and the intro page are reached from
  // the dashboard / footer, not the main menu.
  const items = [
    { href: "/", label: "Tổng quan", active: path === "/" },
    { href: "/jobs", label: "Nhu cầu tuyển dụng", active: path.startsWith("/jobs") || path.startsWith("/rubrics") || path.startsWith("/requisitions") || path.startsWith("/runs") || path.startsWith("/matches") || path.startsWith("/contacts") },
    ...(role === "hr" ? [{ href: "/candidates", label: "Candidate Pool", active: path.startsWith("/candidates") }] : []),
    { href: "/workflows", label: "Hoạt động AI", active: path.startsWith("/workflows") },
    { href: "/activity", label: "Lịch sử hoạt động", active: path.startsWith("/activity") },
  ];
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-8 gap-y-2 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-2">
          <Link href="/" aria-label="RE:CRUIT – Trang chủ">
            <Logo />
          </Link>
          <nav className="flex flex-wrap items-center gap-x-5 gap-y-1" aria-label="Điều hướng chính">
            {items.map((it) => (
              <Link
                key={it.href}
                href={it.href}
                aria-current={it.active ? "page" : undefined}
                className={`relative py-1.5 text-sm font-semibold transition-colors ${it.active ? "text-navy" : "text-muted hover:text-navy"}`}
              >
                {it.label}
                {it.active ? <span className="absolute -bottom-[11px] left-0 h-[3px] w-full rounded bg-orange" /> : null}
              </Link>
            ))}
          </nav>
        </div>
        <label className="flex items-center gap-2 text-sm" title={ROLE_HINT[role]}>
          <span className="text-xs text-muted">Vai trò (mô phỏng)</span>
          <select
            value={role}
            onChange={(e) => setRole(e.target.value as Role)}
            className="cursor-pointer rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm font-semibold text-navy outline-none focus:ring-2 focus:ring-orange/40"
            aria-label="Chọn vai trò (mô phỏng)"
          >
            {(Object.keys(ROLE_LABELS) as Role[]).map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </select>
        </label>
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
          <p className="text-sm text-white/75">AI đề xuất · Hệ thống kiểm chứng · Con người quyết định.</p>
        </div>
        <div className="space-y-1 text-sm sm:text-right">
          <p className="flex flex-wrap gap-x-4 text-white/85 sm:justify-end">
            <Link href="/gioi-thieu" className="hover:underline">Giới thiệu hệ thống</Link>
          </p>
          <p className="text-xs text-white/60">RE:CRUIT · Chuyên đề thực tế – Hệ thống thông tin quản lý · 2026</p>
        </div>
      </div>
    </footer>
  );
}
