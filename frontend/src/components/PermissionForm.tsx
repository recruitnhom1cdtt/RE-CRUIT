"use client";

import { inputClass } from "@/components/ui";
import { PERMISSION_LABEL, SCOPE_LABEL, type PermissionScope, type PermissionStatus } from "@/lib/types";

export type PermissionValue = { status: PermissionStatus; scope: PermissionScope; method: string; evidence: string; expires_at: string };

export const EMPTY_PERMISSION: PermissionValue = { status: "pending", scope: "current_openings", method: "", evidence: "", expires_at: "" };

/** Recording the candidate's data-processing permission: status, purpose scope, how it was given, evidence. */
export function PermissionForm({ value, onChange, statuses = ["pending", "granted", "declined", "revoked", "expired"] }: {
  value: PermissionValue;
  onChange: (v: PermissionValue) => void;
  statuses?: PermissionStatus[];
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="text-sm">
        Trạng thái quyền xử lý dữ liệu
        <select className={inputClass} value={value.status} onChange={(e) => onChange({ ...value, status: e.target.value as PermissionStatus })}>
          {statuses.map((s) => (
            <option key={s} value={s}>
              {PERMISSION_LABEL[s]}
            </option>
          ))}
        </select>
      </label>
      {value.status === "granted" ? (
        <>
          <label className="text-sm">
            Phạm vi mục đích được đồng ý
            <select className={inputClass} value={value.scope} onChange={(e) => onChange({ ...value, scope: e.target.value as PermissionScope })}>
              {(Object.keys(SCOPE_LABEL) as PermissionScope[]).map((s) => (
                <option key={s} value={s}>
                  {SCOPE_LABEL[s]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            Phương thức đồng ý (bắt buộc)
            <input
              className={inputClass}
              placeholder="Ví dụ: email trả lời, biểu mẫu ứng tuyển"
              value={value.method}
              onChange={(e) => onChange({ ...value, method: e.target.value })}
            />
          </label>
          <label className="text-sm">
            Hết hạn (nếu có)
            <input type="date" className={inputClass} value={value.expires_at} onChange={(e) => onChange({ ...value, expires_at: e.target.value })} />
          </label>
        </>
      ) : null}
      <label className="text-sm sm:col-span-2">
        Bằng chứng / ghi chú
        <input
          className={inputClass}
          placeholder="Ví dụ: email ngày 02/12 của ứng viên đồng ý lưu hồ sơ 12 tháng"
          value={value.evidence}
          onChange={(e) => onChange({ ...value, evidence: e.target.value })}
        />
      </label>
      {value.status === "granted" ? (
        <p className="text-xs text-muted sm:col-span-2">
          “Các vị trí đang mở”: chỉ đối sánh với vị trí đã mở tại thời điểm đồng ý. “Talent Pool”: được tìm lại khi có vị trí mới. Hệ thống không tự suy ra quyền dùng CV cho vị trí tương lai.
        </p>
      ) : (
        <p className="text-xs text-muted sm:col-span-2">Chưa có “Đã đồng ý” thì AI không đối sánh hay đánh giá CV này. Tải CV lên không đồng nghĩa với việc ứng viên đã đồng ý.</p>
      )}
    </div>
  );
}
