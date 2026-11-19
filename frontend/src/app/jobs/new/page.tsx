"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Loading } from "@/components/ui";

/** Testers looked for /jobs/new. The upload form lives on the JD list page, so send them there. */
export default function NewJobRedirect() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/jobs#tai-jd-moi");
  }, [router]);
  return <Loading label="Đang mở trang tải JD…" />;
}
