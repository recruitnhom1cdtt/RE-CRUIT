"use client";

import { useEffect, useState } from "react";
import { Button, ErrorText, Hint, Loading, inputClass } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useRole } from "@/lib/role";

type Redacted = { version: number; pending: boolean; segments: { segment_id: string; text: string }[] };

/** The PII separation of a CV was uncertain: nothing of it went to the AI. HR reads the redacted text, lists any
 * words still identifying the person, then confirms; only then the CV goes on to the AI. */
export function PIIReview({ pcId, versionId, version, onDone }: { pcId: number; versionId: number; version: number; onDone: () => void }) {
  const { role } = useRole();
  const [data, setData] = useState<Redacted | null>(null);
  const [terms, setTerms] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Redacted>(`/api/candidates/${pcId}/cv-versions/${versionId}/redacted`, role).then(setData).catch((e: ApiError) => setError(e.message));
  }, [pcId, versionId, role]);

  const confirm = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/candidates/${pcId}/cv-versions/${versionId}/pii-review`, role, {
        method: "POST",
        body: JSON.stringify({ extra_terms: terms.split(/[,;\n]/).map((t) => t.trim()).filter(Boolean) }),
      });
      onDone();
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3 rounded-xl border-l-4 border-orange bg-orange/5 p-4">
      <p className="font-bold text-navy">Kiểm tra ẩn danh CV phiên bản {version}</p>
      <Hint>Hệ thống chưa chắc đã ẩn hết thông tin cá nhân (không thấy nhãn họ tên rõ ràng), nên AI chưa đọc CV này. Đọc bản đã ẩn danh bên dưới; nếu còn sót họ tên, địa chỉ hay thông tin nhận diện, ghi vào ô để ẩn thêm. CV gốc vẫn được giữ.</Hint>
      {data === null ? (
        <Loading />
      ) : (
        <div className="max-h-72 overflow-y-auto whitespace-pre-line rounded-lg bg-surface p-3 text-xs ring-1 ring-border">
          {data.segments.map((s) => s.text).join("\n\n") || "(CV không có nội dung)"}
        </div>
      )}
      <label className="block text-sm">
        Từ cần ẩn thêm (cách nhau bằng dấu phẩy)
        <input className={inputClass} value={terms} onChange={(e) => setTerms(e.target.value)} placeholder="VD: Nguyen Van A, 12 Lê Lợi" />
      </label>
      <ErrorText message={error} />
      <Button size="sm" loading={busy} onClick={confirm}>
        {terms.trim() ? "Ẩn thêm và cho AI xử lý tiếp" : "Đã ẩn đủ, cho AI xử lý tiếp"}
      </Button>
    </div>
  );
}
