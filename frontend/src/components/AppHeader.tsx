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
    { href: "/", label: "Trang chủ", active: path === "/" },
    { href: "/jobs", label: "Vị trí tuyển dụng", active: path !== "/" && path !== "/gop-y" },
    { href: "/gop-y", label: "Góp ý", active: path === "/gop-y" },
  ];
  return (
    <header className="sticky top-0 z-30">
      {/* Top strip: principle of the product */}
      <div className="navy-gradient text-xs text-white/85">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-1.5">
          <span>
            AI đề xuất <span className="text-amber">·</span> Hệ thống kiểm chứng <span className="text-amber">·</span> Con người quyết định
          </span>
          <span className="hidden sm:inline">Sàng lọc CV thực tập sinh và mới tốt nghiệp khối BA – công nghệ</span>
        </div>
      </div>
      <div className="border-b border-border bg-surface/95 shadow-[0_6px_20px_-12px_rgba(11,42,143,0.25)] backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-2.5">
          <Link href="/" aria-label="RE:CRUIT – Trang chủ">
            <Logo />
          </Link>
          <nav className="order-3 flex w-full items-center gap-6 sm:order-none sm:w-auto" aria-label="Điều hướng chính">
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
    <footer className="navy-gradient chevrons mt-12 text-white">
      <div className="mx-auto grid max-w-6xl gap-6 px-4 py-8 sm:grid-cols-3">
        <div className="space-y-2">
          <Logo light />
          <p className="text-sm text-white/75">Hệ thống AI Agent hỗ trợ sàng lọc CV dựa trên bằng chứng có thể kiểm chứng.</p>
        </div>
        <div className="space-y-1 text-sm">
          <p className="font-semibold text-amber">Nguyên tắc</p>
          <p className="text-white/80">Điểm do Python tính theo rubric đã khóa. Thông tin cá nhân được tách trước khi gửi cho AI.</p>
        </div>
        <div className="space-y-1 text-sm">
          <p className="font-semibold text-amber">Dữ liệu</p>
          <p className="text-white/80">Bản demo chỉ dùng JD và CV mẫu. Không tải CV thật của bất kỳ ai.</p>
        </div>
      </div>
      <div className="border-t border-white/10 py-3 text-center text-xs text-white/60">RE:CRUIT · Chuyên đề thực tế – Hệ thống thông tin quản lý · 2026</div>
    </footer>
  );
}
