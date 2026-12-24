"use client";

import { useState } from "react";
import { Button } from "@/ui/primitives/Button";
import { Segmented } from "@/ui/primitives/Segmented";
import { t } from "@/ui/strings";
import { CheckForm } from "../CheckForm";
import { ScheduleForm, TEMPLATES, type Template } from "../ScheduleForm";
import { TriggerForm } from "../TriggerForm";

export function NewRoutine({ template, onTemplate, onDone }: { template: Template | null; onTemplate: (template: Template | null) => void; onDone: () => void }) {
  const [kind, setKind] = useState<"clock" | "event" | "check">("clock");
  return (
    <div className="flex flex-col gap-5">
      <Segmented label={t("schedules.kind")} value={kind} options={[{ value: "clock", label: t("schedules.kind.clock") }, { value: "event", label: t("schedules.kind.event") }, { value: "check", label: t("schedules.kind.check") }]} onChange={setKind} />
      {kind === "clock" ? (
        <>
          <div className="flex flex-col gap-2">
            <span className="text-md text-ink-secondary">{t("schedules.templates")}</span>
            <div className="flex flex-wrap gap-2">
              {TEMPLATES.map((item) => (
                <Button key={item.title} variant={template === item ? "primary" : "secondary"} aria-pressed={template === item} onClick={() => onTemplate(template === item ? null : item)}>{t(item.title)}</Button>
              ))}
            </div>
          </div>
          <ScheduleForm key={template?.title ?? "blank"} template={template} onSaved={onDone} />
        </>
      ) : kind === "event" ? (
        <TriggerForm onSaved={onDone} />
      ) : (
        <CheckForm onSaved={onDone} />
      )}
    </div>
  );
}

