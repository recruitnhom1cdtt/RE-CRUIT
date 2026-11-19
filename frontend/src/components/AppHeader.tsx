"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ROLE_HINT, ROLE_LABELS, type Role, useRole } from "@/lib/role";

export function AppHeader() {
  const { role, setRole } = useRole();
  const path = usePathname();
  const navClass = (active: boolean) =>
    `text-sm hover:text-foreground ${active ? "font-medium text-foreground" : "text-muted"}`;
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <nav className="flex items-center gap-5" aria-label="Điều hướng chính">
          <Link href="/" className="text-lg font-semibold tracking-tight">
            RE:CRUIT
          </Link>
          <Link href="/" className={navClass(path === "/")}>
            Trang chủ
          </Link>
          <Link href="/jobs" className={navClass(path !== "/" && path !== "/gop-y")}>
            Vị trí tuyển dụng
          </Link>
          <Link href="/gop-y" className={navClass(path === "/gop-y")}>
            Góp ý
          </Link>
        </nav>
        <label className="flex items-center gap-2 text-sm" title={ROLE_HINT[role]}>
          <span className="text-muted">Vai trò (mô phỏng):</span>
          <select
            value={role}
            onChange={(e) => setRole(e.target.value as Role)}
            className="rounded-md border border-border bg-surface px-2 py-1"
            aria-label="Chọn vai trò"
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
