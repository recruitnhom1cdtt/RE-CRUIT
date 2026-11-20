"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useRole } from "@/lib/role";
import type { AnswersResponse, InterviewAnswer } from "@/lib/types";

/** Interview answers of one candidate, keyed "question:12" / "clarification:3", plus the human rating summary. */
export function useAnswers(runId: string, candidateId: string) {
  const { role } = useRole();
  const [data, setData] = useState<AnswersResponse>({ answers: [], summary: { rated: 0, average: null } });

  const load = useCallback(() => {
    api<AnswersResponse>(`/api/runs/${runId}/candidates/${candidateId}/answers`, role).then(setData).catch(() => undefined);
  }, [runId, candidateId, role]);
  useEffect(load, [load]);

  const byKey = Object.fromEntries(data.answers.map((a) => [`${a.target_type}:${a.target_id}`, a]));
  const update = (a: InterviewAnswer) => {
    setData((d) => {
      const others = d.answers.filter((x) => x.id !== a.id);
      const answers = [...others, a];
      const rated = answers.map((x) => x.human_rating).filter((r): r is number => !!r);
      return { answers, summary: { rated: rated.length, average: rated.length ? rated.reduce((s, r) => s + r, 0) / rated.length : null } };
    });
  };
  return { byKey, summary: data.summary, update };
}
