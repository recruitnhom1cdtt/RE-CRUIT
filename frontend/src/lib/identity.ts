"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { Identity } from "@/lib/types";

/** "browser-download-2026…-1-CV_01.pdf" -> "CV_01" (browsers sometimes prefix downloaded files). */
export function cleanFilename(name: string | null | undefined): string {
  if (!name) return "";
  return name.replace(/^browser-download-[^-]*(-[^-]*)*?-\d+-/i, "").replace(/\.(pdf|docx)$/i, "");
}

/** Human label for a candidate: name found in the CV, else the cleaned file name, else the code. */
export function candidateLabel(id: Identity | undefined, candidateId: string): string {
  return id?.full_name?.trim() || cleanFilename(id?.original_filename) || candidateId;
}

/**
 * Names for every candidate of a run (decision 19/11/2026: HR and Hiring Manager both see names).
 * The backend audits each call; the LLM never receives these values.
 */
export function useIdentities(runId: string | number | null | undefined, refreshKey: string | number = ""): Record<string, Identity> {
  const { role } = useRole();
  const [ids, setIds] = useState<Record<string, Identity>>({});
  useEffect(() => {
    if (runId === null || runId === undefined || runId === "") return;
    api<Identity[]>(`/api/runs/${runId}/identities`, role)
      .then((rows) => setIds(Object.fromEntries(rows.map((r) => [r.candidate_id, r]))))
      .catch(() => setIds({}));
  }, [runId, role, refreshKey]);
  return ids;
}
