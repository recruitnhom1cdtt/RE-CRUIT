"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ContactsList } from "@/components/ContactsList";
import { Hint, Loading, PageHeader } from "@/components/ui";
import { useRole } from "@/lib/role";
import { CONTACT_LABEL } from "@/lib/types";

function ContactsPage() {
  const { role } = useRole();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  if (role !== "hr") return <Hint>Quản lý liên hệ ứng viên do HR thực hiện.</Hint>;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Liên hệ ứng viên"
        subtitle="Kết quả liên hệ mới nhất theo từng ứng viên và vị trí. HR liên hệ ngoài hệ thống, rồi ghi nhận ở trang đánh giá của ứng viên."
      />
      <div className="flex flex-wrap gap-2">
        {["", ...Object.keys(CONTACT_LABEL)].map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setStatus(k)}
            className={`rounded-full px-3 py-1.5 text-sm font-semibold ring-1 ${status === k ? "bg-navy text-white ring-navy" : "bg-surface text-muted ring-border hover:text-navy"}`}
          >
            {k ? CONTACT_LABEL[k] : "Tất cả"}
          </button>
        ))}
      </div>
      <ContactsList status={status} />
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <ContactsPage />
    </Suspense>
  );
}
