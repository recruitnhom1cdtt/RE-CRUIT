/** The lifecycle of one position, as one shared model for every page (stepper, next step, lists). */
import type { Role } from "./role";
import type { JobStatus, Position } from "./types";

export type StageKey = "jd" | "approve" | "open" | "contact";

export const STAGES: { key: StageKey; label: string; who: string }[] = [
  { key: "jd", label: "Soạn JD và rubric", who: "HR + Job Creation Agent" },
  { key: "approve", label: "Phê duyệt", who: "Hiring Manager" },
  { key: "open", label: "Mở – đối sánh từ kho", who: "Agent tự chạy" },
  { key: "contact", label: "Xem đánh giá, liên hệ", who: "HR" },
];

export const stageIndex = (k: StageKey) => STAGES.findIndex((s) => s.key === k);

export function stageOf(p: Pick<Position, "status" | "counts">): StageKey {
  if (p.status === "draft") return "jd";
  if (p.status === "pending_approval") return "approve";
  if ((p.counts?.evaluated ?? 0) > 0) return "contact";
  return "open";
}

export const ENDED: JobStatus[] = ["closed", "cancelled"];

export type NextStep = {
  /** Who must act now; null = nobody is blocked (the agents keep working). */
  who: Role | null;
  title: string;
  text: string;
  /** Tab of the position page (or a full href) where the action lives. */
  tab?: "jd" | "rubric" | "ung-vien" | "lich-su";
  href?: string;
  cta: string;
};

export function nextStep(p: Position): NextStep {
  const latest = p.latest_rubric;
  if (p.status === "closed" || p.status === "cancelled") {
    return { who: null, title: `Vị trí ${p.status === "closed" ? "đã đóng" : "đã hủy"}`, text: "Kết quả và lịch sử vẫn được giữ để tra cứu.", tab: "lich-su", cta: "Xem lịch sử" };
  }
  if (latest?.status === "hr_reviewed") {
    return {
      who: "hiring_manager",
      title: "Phê duyệt JD và rubric",
      text: "HR đã gửi. Kiểm tra JD và tiêu chí. Phê duyệt thì vị trí mở và agent tự tìm ứng viên trong kho; chưa ổn thì yêu cầu chỉnh sửa.",
      tab: "rubric",
      cta: "Xem để phê duyệt",
    };
  }
  if (p.status === "draft" || latest?.status === "draft") {
    if (p.review_comment) {
      return { who: "hr", title: "Sửa theo góp ý của Hiring Manager", text: p.review_comment, tab: "jd", cta: "Mở JD và trao đổi với agent" };
    }
    if (!latest) {
      return { who: "hr", title: "Nhờ agent đề xuất rubric", text: "JD đã có. Trao đổi thêm với agent nếu cần, rồi bấm “Đề xuất rubric từ JD”.", tab: "jd", cta: "Mở JD" };
    }
    if (p.rubric_outdated) {
      return { who: "hr", title: "Rubric chưa theo JD mới", text: "JD vừa được sửa. Đề xuất lại rubric, hoặc tự chỉnh rubric cho khớp, rồi gửi phê duyệt.", tab: "jd", cta: "Mở JD" };
    }
    return {
      who: "hr",
      title: p.status === "draft" ? "Rà soát rubric và gửi phê duyệt" : "Rubric phiên bản mới chờ gửi duyệt",
      text: "Xem các tiêu chí agent đề xuất, chỉnh nếu cần, rồi bấm “Gửi Hiring Manager phê duyệt”.",
      tab: "rubric",
      cta: "Mở rubric",
    };
  }
  if (p.status === "paused") {
    return { who: "hr", title: "Vị trí đang tạm dừng", text: "Agent không đối sánh ứng viên mới cho vị trí này cho tới khi mở lại.", tab: "jd", cta: "Xem vị trí" };
  }
  const c = p.counts;
  if (c.needs_hr_review > 0) {
    return { who: "hr", title: `${c.needs_hr_review} ứng viên AI chưa chắc chắn`, text: "Xem lý do AI đưa ra và quyết định có đánh giá chi tiết hay không.", tab: "ung-vien", cta: "Xem ứng viên" };
  }
  if (c.evaluated > c.contacted) {
    return {
      who: "hr",
      title: `${c.evaluated - c.contacted} ứng viên đã đánh giá, chưa liên hệ`,
      text: "Xem bằng chứng, ghi phản hồi đồng ý/không đồng ý với đánh giá, rồi ghi nhận kết quả liên hệ.",
      tab: "ung-vien",
      cta: "Xem ứng viên",
    };
  }
  return {
    who: null,
    title: "Vị trí đang mở",
    text: "Agent tự đối sánh mỗi khi có CV mới được đồng ý xử lý dữ liệu. Tải CV vào Kho ứng viên để có thêm ứng viên.",
    href: "/candidates",
    cta: "Mở Kho ứng viên",
  };
}
