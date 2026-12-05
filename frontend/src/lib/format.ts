export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" });
}

export function fmtScore(v: number | null | undefined): string {
  return v === null || v === undefined ? "–" : v.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
}

/** Tailwind classes for a small status pill by tone. */
export function pill(tone: "green" | "orange" | "red" | "navy" | "gray"): string {
  return {
    green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    orange: "bg-orange/10 text-orange ring-orange/30",
    red: "bg-red-50 text-red-700 ring-red-200",
    navy: "bg-navy/10 text-navy ring-navy/20",
    gray: "bg-background text-muted ring-border",
  }[tone] + " inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1";
}

export const JOB_TONE: Record<string, Parameters<typeof pill>[0]> = {
  draft: "gray", pending_approval: "orange", open: "green", paused: "navy", closed: "gray", cancelled: "red",
};
export const CANDIDATE_TONE: Record<string, Parameters<typeof pill>[0]> = {
  active: "green", needs_review: "orange", incomplete: "gray", restricted: "red", archived: "gray",
};
export const MATCH_TONE: Record<string, Parameters<typeof pill>[0]> = {
  queued: "gray", matching: "navy", matched: "green", not_matched: "gray", evaluation_pending: "navy", evaluating: "navy",
  evaluated: "green", needs_hr_review: "orange", error: "red", stale: "gray", removed: "gray",
};
export const CONTACT_TONE: Record<string, Parameters<typeof pill>[0]> = {
  not_contacted: "gray", approved_to_contact: "navy", contacted: "navy", interested: "green", not_interested: "red", no_response: "orange",
};
