/** The lifecycle of one position, as one shared model for every page (stepper, next step, lists).
 *
 * Business flow (one line, AI supports, HR decides):
 *  1 Nhu cầu & JD → 2 Tiêu chí (rubric) → 3 Phê duyệt → 4 Đang mở: HR chọn ứng viên từ Candidate Pool, agent matching và đánh giá bằng chứng
 *  → 5 HR rà soát, liên hệ và ghi nhận kết quả.
 */
import type { Role } from "./role";
import type { JobStatus, Position } from "./types";

export type StageKey = "jd" | "rubric" | "approve" | "open" | "review";

export const STAGES: { key: StageKey; label: string; who: string }[] = [
  { key: "jd", label: "Nhu cầu & JD", who: "HR · agent soạn" },
  { key: "rubric", label: "Tiêu chí đánh giá", who: "HR · agent đề xuất" },
  { key: "approve", label: "Phê duyệt", who: "Hiring Manager" },
  { key: "open", label: "Đang mở · HR chọn ứng viên", who: "HR chọn · agent đánh giá" },
  { key: "review", label: "Rà soát & liên hệ", who: "HR" },
];

export const stageIndex = (k: StageKey) => STAGES.findIndex((s) => s.key === k);

export function stageOf(p: Pick<Position, "status" | "counts" | "latest_rubric">): StageKey {
  if (p.status === "draft") return p.latest_rubric ? "rubric" : "jd";
  if (p.status === "pending_approval") return "approve";
  if ((p.counts?.evaluated ?? 0) > 0 || (p.counts?.needs_hr_review ?? 0) > 0) return "review";
  return "open";
}

export const ENDED: JobStatus[] = ["closed", "cancelled"];

export type JobTab = "tong-quan" | "rubric" | "ung-vien" | "danh-gia" | "lien-he";

export type NextStep = {
  /** Who must act now; null = nobody is blocked (the agents keep working). */
  who: Role | null;
  title: string;
  text: string;
  /** Tab of the position page (or a full href) where the action lives. */
  tab?: JobTab;
  href?: string;
  cta: string;
};

export function nextStep(p: Position): NextStep {
  const latest = p.latest_rubric;
  const rubricHref = latest ? `/rubrics/${latest.id}` : undefined;
  if (p.status === "closed" || p.status === "cancelled") {
    return { who: null, title: `Vị trí ${p.status === "closed" ? "đã đóng" : "đã hủy"}`, text: "Kết quả đánh giá và lịch sử liên hệ vẫn được giữ để tra cứu.", tab: "ung-vien", cta: "Xem ứng viên" };
  }
  if (latest?.status === "hr_reviewed") {
    return {
      who: "hiring_manager",
      title: "Phê duyệt JD và tiêu chí",
      text: "HR đã gửi. Xem từng tiêu chí, rồi phê duyệt để mở vị trí hoặc yêu cầu HR chỉnh sửa.",
      tab: "rubric",
      href: rubricHref,
      cta: "Xem và phê duyệt",
    };
  }
  if (p.status === "draft" || latest?.status === "draft") {
    if (p.review_comment) {
      return { who: "hr", title: "Sửa theo góp ý của Hiring Manager", text: p.review_comment, tab: "tong-quan", cta: "Mở JD" };
    }
    if (!latest) {
      return { who: "hr", title: "Đề xuất tiêu chí từ JD", text: "Kiểm tra JD, trao đổi với agent nếu cần, rồi bấm “Đề xuất rubric từ JD”.", tab: "tong-quan", cta: "Mở JD" };
    }
    if (p.rubric_outdated) {
      return { who: "hr", title: "Tiêu chí chưa theo JD mới", text: "JD vừa được sửa. Đề xuất lại rubric hoặc tự chỉnh cho khớp, rồi gửi phê duyệt.", tab: "tong-quan", cta: "Mở JD" };
    }
    return {
      who: "hr",
      title: p.status === "draft" ? "Rà soát tiêu chí và gửi phê duyệt" : "Tiêu chí phiên bản mới chờ gửi duyệt",
      text: "Xem các tiêu chí agent đề xuất, chỉnh nếu cần, rồi gửi Hiring Manager phê duyệt.",
      tab: "rubric",
      href: rubricHref,
      cta: "Rà soát tiêu chí",
    };
  }
  if (p.status === "paused") {
    return { who: "hr", title: "Vị trí đang tạm dừng", text: "HR không thêm được ứng viên mới cho vị trí này cho tới khi mở lại.", tab: "ung-vien", cta: "Xem ứng viên" };
  }
  const c = p.counts;
  if (c.needs_hr_review > 0) {
    return { who: "hr", title: `${c.needs_hr_review} ứng viên cần HR quyết định`, text: "AI thấy phù hợp một phần. Xem lý do và quyết định có đánh giá chi tiết hay không.", tab: "ung-vien", cta: "Xem ứng viên" };
  }
  if (c.evaluated > c.contacted) {
    return {
      who: "hr",
      title: `${c.evaluated - c.contacted} ứng viên đã đánh giá, chưa liên hệ`,
      text: "Xem bằng chứng, ghi đồng ý hoặc không đồng ý với đánh giá, rồi ghi nhận kết quả liên hệ.",
      tab: "danh-gia",
      cta: "Xem đánh giá",
    };
  }
  return {
    who: "hr",
    title: c.matches ? "Vị trí đang mở" : "Chọn ứng viên cho vị trí",
    text: "HR chọn ứng viên từ Candidate Pool; agent chỉ matching và đánh giá những người HR đã chọn.",
    tab: "ung-vien",
    cta: "Thêm ứng viên từ Candidate Pool",
  };
}
