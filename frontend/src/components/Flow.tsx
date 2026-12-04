"use client";

import Link from "next/link";
import { STAGES, stageIndex, type JobTab, type NextStep, type StageKey } from "@/lib/flow";
import { ROLE_LABELS, useRole } from "@/lib/role";

/** The 5 steps of a position's lifecycle with the current one highlighted. */
export function Stepper({ stage }: { stage: StageKey }) {
  const cur = stageIndex(stage);
  return (
    <ol className="grid grid-cols-5 gap-1" aria-label="Quy trình tuyển dụng">
      {STAGES.map((s, i) => {
        const state = i < cur ? "done" : i === cur ? "current" : "todo";
        return (
          <li key={s.key} className="relative flex flex-col items-center gap-1 text-center" aria-current={state === "current" ? "step" : undefined}>
            {i > 0 ? <span className={`absolute right-1/2 top-3 h-0.5 w-full ${i <= cur ? "bg-navy" : "bg-border"}`} aria-hidden /> : null}
            <span
              className={`relative z-10 flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${
                state === "done" ? "bg-navy text-white" : state === "current" ? "bg-orange text-white ring-4 ring-orange/20" : "bg-border text-muted"
              }`}
            >
              {state === "done" ? "✓" : i + 1}
            </span>
            <span className={`text-xs leading-tight ${state === "current" ? "font-bold text-navy" : state === "done" ? "text-foreground" : "text-muted"}`}>
              {s.label}
            </span>
            <span className="hidden text-[11px] text-muted md:block">{s.who}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** Compact version for lists: dots + the name of the current step. */
export function MiniStepper({ stage }: { stage: StageKey }) {
  const cur = stageIndex(stage);
  return (
    <span className="inline-flex items-center gap-2 text-xs" title={`Bước ${cur + 1}/${STAGES.length}: ${STAGES[cur].label}`}>
      <span className="inline-flex gap-0.5" aria-hidden>
        {STAGES.map((s, i) => (
          <span key={s.key} className={`h-1.5 w-3 rounded-full ${i < cur ? "bg-navy" : i === cur ? "bg-orange" : "bg-border"}`} />
        ))}
      </span>
      <span className="text-muted">{STAGES[cur].label}</span>
    </span>
  );
}

/** One box: what happens next, who does it, one button. If it is another role's turn, the button switches role
 * (the trial has one person playing both roles). */
export function NextStepCard({ step, jobId, onTab }: { step: NextStep; jobId: number; onTab?: (tab: JobTab) => void }) {
  const { role, setRole } = useRole();
  const otherTurn = step.who !== null && step.who !== role;
  const href = step.href ?? `/jobs/${jobId}${step.tab ? `#${step.tab}` : ""}`;
  const btn = "skew-btn brand-gradient px-5 py-2.5 text-sm text-white shadow-md";

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0 space-y-0.5">
        <p className="text-xs font-bold uppercase tracking-wider text-orange">
          Bước tiếp theo{step.who ? ` · ${ROLE_LABELS[step.who]}` : " · không cần thao tác"}
        </p>
        <p className="font-bold text-navy">{step.title}</p>
        <p className="text-sm text-muted">{step.text}</p>
      </div>
      <div className="shrink-0">
        {otherTurn ? (
          <button type="button" className="rounded-md px-4 py-2 text-sm font-semibold text-navy ring-1 ring-border hover:bg-background" onClick={() => setRole(step.who!)}>
            Chuyển sang vai trò {ROLE_LABELS[step.who!]}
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

/** Stepper + next step in one bordered block at the top of a position page. */
export function FlowHeader({ stage, step, jobId, onTab, ended }: { stage: StageKey; step: NextStep; jobId: number; onTab?: (tab: JobTab) => void; ended?: boolean }) {
  return (
    <section className="space-y-4 rounded-xl bg-surface p-4 shadow-sm ring-1 ring-border">
      {ended ? null : <Stepper stage={stage} />}
      <div className={ended ? "" : "border-t border-border pt-4"}>
        <NextStepCard step={step} jobId={jobId} onTab={onTab} />
      </div>
    </section>
  );
}
