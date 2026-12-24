"use client";

import { useState, type ReactNode } from "react";
import type { RoutineDetail } from "@/ui/client/contracts.generated";
import { useSkills } from "@/ui/client/work";
import { Field } from "@/ui/primitives/Field";
import { Input } from "@/ui/primitives/Input";
import { t } from "@/ui/strings";

/** What a routine has beyond what starts it, on its page's form: how it's known to be done, and
 *  the values it gives its skill. */
export function useExtras(detail: RoutineDetail | undefined): { fields: ReactNode; values: { success_check?: string; arguments?: Record<string, string> } } {
  const routine = detail?.routine;
  const skills = useSkills().data?.skills ?? [];
  const [done, setDone] = useState(routine?.success_check ?? "");
  const [given, setGiven] = useState<Record<string, string>>(routine?.arguments ?? {});
  if (!routine) return { fields: null, values: {} };
  const names = skills.filter((skill) => routine.skills.includes(skill.name)).flatMap((skill) => skill.arguments ?? []);
  return {
    fields: (
      <>
        <Field label={t("routine.doneWhen")}>{({ invalid, ...control }) => <Input invalid={invalid} value={done} maxLength={2000} onChange={(event) => setDone(event.target.value)} {...control} />}</Field>
        {names.map((arg) => (
          <Field key={arg.name} label={arg.name}>{({ invalid, ...control }) => <Input invalid={invalid} value={given[arg.name] ?? ""} placeholder={arg.default ?? ""} onChange={(event) => setGiven({ ...given, [arg.name]: event.target.value })} {...control} />}</Field>
        ))}
      </>
    ),
    values: { success_check: done.trim(), arguments: given },
  };
}
