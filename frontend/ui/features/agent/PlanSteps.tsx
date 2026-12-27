"use client";

import type { TeamTask } from "@/ui/client/contracts.generated";
import { StepMark } from "@/ui/primitives/Checkbox";
import { StateMark } from "@/ui/primitives/StateMark";
import { Step, Steps } from "@/ui/primitives/Steps";

/** An agent's own plan for the work it was given, as steps like any task's. */
export function PlanSteps({ plan, working }: { plan: NonNullable<TeamTask["plan"]>; working: boolean }) {
  return (
    <Steps>
      {plan.map((step, index) => {
        const state = step.state === "done" ? "done" : step.state === "in_progress" ? "current" : "open";
        return <Step key={index} state={state} mark={state === "current" && working ? <StateMark state="working" /> : <StepMark label="" state={state} />} text={step.text} result={step.note} />;
      })}
    </Steps>
  );
}
