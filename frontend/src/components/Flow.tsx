"use client";

import Link from "next/link";
import { STAGES, stageIndex, type NextStep, type StageKey } from "@/lib/flow";
import { ROLE_LABELS, useRole } from "@/lib/role";

/** The 4 steps of a position's lifecycle with the current one highlighted. */
export function Stepper({ stage }: { stage: StageKey }) {
  const cur = stageIndex(stage);
  return (
    <ol className="grid grid-cols-4 gap-1 rounded-xl bg-surface p-3 shadow-sm ring-1 ring-border" aria-label="Quy trình tuyển dụng">
      {STAGES.map((s, i) => {
        const state = i < cur ? "done" : i === cur ? "current" : "todo";
        return (
          <li key={s.key} className="relative flex flex-col items-center gap-1 text-center" aria-current={state === "current" ? "step" : undefined}>
            {i > 0 ? (
              <span className={`absolute right-1/2 top-4 h-0.5 w-full ${i <= cur ? "bg-navy" : "bg-border"}`} aria-hidden />
            ) : null}
            <span
              className={`relative z-10 flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold ${
                state === "done" ? "bg-navy text-white" : state === "current" ? "brand-gradient text-white ring-4 ring-orange/25" : "bg-border text-muted"
              }`}
            >
              {state === "done" ? "✓" : i + 1}
            </span>
            <span className={`text-xs leading-tight sm:text-sm ${state === "current" ? "font-bold text-navy" : state === "done" ? "text-foreground" : "text-muted"}`}>
              {s.label}
            </span>
            <span className="hidden text-[11px] text-muted sm:block">{s.who}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** Compact version for lists: 4 dots + the name of the current step. */
export function MiniStepper({ stage }: { stage: StageKey }) {
  const cur = stageIndex(stage);
  return (
    <span className="inline-flex items-center gap-2 text-xs" title={`Bước ${cur + 1}/${STAGES.length}: ${STAGES[cur].label}`}>
      <span className="inline-flex gap-1" aria-hidden>
        {STAGES.map((s, i) => (
          <span key={s.key} className={`h-2 w-4 rounded-full ${i < cur ? "bg-navy" : i === cur ? "bg-orange" : "bg-border"}`} />
        ))}
      </span>
      <span>
        Bước {cur + 1}/{STAGES.length}: <b className="text-navy">{STAGES[cur].label}</b>
      </span>
    </span>
  );
}

/** One box that says what happens next, who does it, and one button to do it.
 * If it is another role's turn, the button switches role (the trial has one person playing both roles). */
export function NextStepCard({ step, jobId, onTab }: { step: NextStep; jobId: number; onTab?: (tab: NonNullable<NextStep["tab"]>) => void }) {
  const { role, setRole } = useRole();
  const otherTurn = step.who !== null && step.who !== role;
  const href = step.href ?? `/jobs/${jobId}${step.tab ? `#${step.tab}` : ""}`;
  const btn = "skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md";

  return (
    <div className="flex flex-col gap-3 rounded-xl border-l-4 border-orange bg-orange/5 p-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0 space-y-1">
        <p className="text-xs font-bold uppercase tracking-wider text-orange">
          Bước tiếp theo{step.who ? ` · ${ROLE_LABELS[step.who]} làm` : ""}
        </p>
        <p className="text-base font-bold text-navy">{step.title}</p>
        <p className="text-sm text-muted">{step.text}</p>
        {otherTurn ? (
          <p className="text-sm">
            Bạn đang ở vai trò <b>{ROLE_LABELS[role]}</b>, nên việc này đang chờ <b>{ROLE_LABELS[step.who!]}</b>.
          </p>
        ) : null}
      </div>
      <div className="shrink-0">
        {otherTurn ? (
          <button type="button" className={btn} onClick={() => setRole(step.who!)}>
            <span>Chuyển sang vai trò {ROLE_LABELS[step.who!]}</span>
          </button>
        ) : onTab && step.tab && !step.href ? (
          <button type="button" className={btn} onClick={() => onTab(step.tab!)}>
            <span>{step.cta} →</span>
          </button>
        ) : (
          <Link href={href} className={`inline-block ${btn}`}>
            <span>{step.cta} →</span>
          </Link>
        )}
      </div>
    </div>
  );
}
