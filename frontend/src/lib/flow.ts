/** The hiring process of one position, as one shared model for every page (stepper, next step, lists). */
import type { Role } from "./role";
import type { RubricStatus } from "./types";

export type StageKey = "jd" | "review" | "approve" | "screen" | "decide";

export const STAGES: { key: StageKey; label: string; who: string }[] = [
  { key: "jd", label: "JD và rubric nháp", who: "Agent soạn" },
  { key: "review", label: "HR rà soát", who: "HR" },
  { key: "approve", label: "Duyệt và khóa rubric", who: "Hiring Manager" },
  { key: "screen", label: "Nhận và sàng lọc CV", who: "Agent + HR" },
  { key: "decide", label: "Quyết định, phỏng vấn", who: "HR + Hiring Manager" },
];

export type PositionState = {
  /** Status of the newest rubric version, null when the JD has not been analysed yet. */
  latestStatus: RubricStatus | null;
  /** Some version is locked (CVs can be screened even while a newer draft is being reviewed). */
  hasLocked: boolean;
  scored: number;
  undecided: number;
};

export function stageOf(s: PositionState): StageKey {
  if (!s.latestStatus) return "jd";
  if (s.latestStatus === "draft") return "review";
  if (s.latestStatus === "hr_reviewed") return "approve";
  return s.scored > 0 ? "decide" : "screen";
}

export const stageIndex = (k: StageKey) => STAGES.findIndex((s) => s.key === k);

export type NextStep = {
  /** Who must act now; null = nobody is blocked (the agents keep working). */
  who: Role | null;
  title: string;
  text: string;
  /** Tab of the position page (or a full href) where the action lives. */
  tab?: "noi-dung-jd" | "rubric" | "sang-loc" | "ung-vien";
  href?: string;
  cta: string;
};

export function nextStep(s: PositionState, ids: { jobId: number; rubricId?: number | null }): NextStep {
  const rubricHref = ids.rubricId ? `/rubrics/${ids.rubricId}` : undefined;
  switch (stageOf(s)) {
    case "jd":
      return {
        who: "hr",
        title: "Phân tích JD thành rubric",
        text: "JD đã có. Cho agent đọc JD và đề xuất bộ tiêu chí chấm (rubric), khoảng 1 phút.",
        tab: "rubric",
        cta: "Mở phần Rubric",
      };
    case "review":
      return {
        who: "hr",
        title: "Rà soát JD và rubric nháp",
        text: "Đọc JD và các tiêu chí agent đề xuất, sửa nếu cần, rồi bấm “Đánh dấu HR đã rà soát”.",
        href: rubricHref,
        tab: "rubric",
        cta: "Mở rubric để rà soát",
      };
    case "approve":
      return {
        who: "hiring_manager",
        title: "Phê duyệt và khóa rubric",
        text: "HR đã rà soát. Hiring Manager kiểm tra yêu cầu chuyên môn rồi khóa. Sau khi khóa, vị trí bắt đầu nhận CV.",
        href: rubricHref,
        tab: "rubric",
        cta: "Mở rubric để duyệt",
      };
    case "screen":
      return {
        who: "hr",
        title: "Nhận CV và sàng lọc",
        text: "Rubric đã khóa. Tải CV trực tiếp cho vị trí này, hoặc thả CV vào Hộp CV chung để agent tự xếp vào đúng vị trí.",
        tab: "sang-loc",
        cta: "Tải CV để sàng lọc",
      };
    case "decide":
      return s.undecided > 0
        ? {
            who: null,
            title: `${s.undecided} ứng viên chờ quyết định`,
            text: "Xem điểm và bằng chứng của từng ứng viên, rồi chọn Mời phỏng vấn / Cần cân nhắc / Không phù hợp. HR hoặc Hiring Manager đều quyết được.",
            tab: "ung-vien",
            cta: "Xem ứng viên",
          }
        : {
            who: null,
            title: "Đã quyết định hết ứng viên hiện có",
            text: "Ứng viên được mời phỏng vấn có sẵn câu hỏi phỏng vấn trong trang chi tiết. Vẫn có thể nhận thêm CV.",
            tab: "ung-vien",
            cta: "Xem ứng viên",
          };
  }
}
