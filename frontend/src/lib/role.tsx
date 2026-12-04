"use client";

/**
 * Simulated role selection (PROJECT_CONTEXT §3). No authentication in the MVP:
 * the chosen role is sent as the `X-Role` header and enforced by the backend.
 */
import { createContext, useContext, useEffect, useState } from "react";

export type Role = "hr" | "hiring_manager";

export const ROLE_LABELS: Record<Role, string> = {
  hr: "HR / Recruiter",
  hiring_manager: "Hiring Manager",
};

export const ROLE_HINT: Record<Role, string> = {
  hr: "Soạn JD cùng agent, gửi phê duyệt, quản lý kho ứng viên và quyền dữ liệu, xem đánh giá, ghi nhận liên hệ.",
  hiring_manager: "Phê duyệt JD và rubric (hoặc yêu cầu chỉnh sửa), xem ứng viên phù hợp và bằng chứng đánh giá.",
};

const STORAGE_KEY = "recruit.role";

type RoleCtx = { role: Role; setRole: (r: Role) => void };
const Ctx = createContext<RoleCtx | null>(null);

export function RoleProvider({ children }: { children: React.ReactNode }) {
  const [role, setRoleState] = useState<Role>("hr");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "hr" || saved === "hiring_manager") setRoleState(saved);
    } catch {
      /* storage unavailable: keep default */
    }
  }, []);

  const setRole = (r: Role) => {
    setRoleState(r);
    try {
      window.localStorage.setItem(STORAGE_KEY, r);
    } catch {
      /* ignore */
    }
  };

  return <Ctx.Provider value={{ role, setRole }}>{children}</Ctx.Provider>;
}

export function useRole(): RoleCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useRole must be used inside RoleProvider");
  return ctx;
}
