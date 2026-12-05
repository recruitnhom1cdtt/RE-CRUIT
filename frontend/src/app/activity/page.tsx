"use client";

import { AgentActivity } from "@/components/AgentActivity";
import { PageHeader } from "@/components/ui";

/** Every action of the agents and of people (HR, Hiring Manager), newest first. */
export default function ActivityPage() {
  return (
    <div className="space-y-5">
      <PageHeader
        title="Lịch sử hoạt động"
        subtitle="Thao tác của con người và các agent trên toàn hệ thống: tạo JD, phê duyệt, chọn ứng viên, matching, đánh giá, liên hệ."
      />
      <AgentActivity limit={200} title="Nhật ký hoạt động" />
    </div>
  );
}
