"use client";

import type { ReactNode } from "react";
import { useRouter } from "next/navigation";
import { copyText } from "@/ui/client/browser";
import type { MessagePerson, PersonRef } from "@/ui/client/contracts.generated";
import { participantHandle } from "@/ui/client/messageIdentity";
import { useRooms } from "@/ui/client/messages";
import { Avatar } from "@/ui/primitives/Avatar";
import { Badge } from "@/ui/primitives/Badge";
import { Button } from "@/ui/primitives/Button";
import { Popover } from "@/ui/primitives/Popover";
import { t } from "@/ui/strings";

/** Their time now, where they are; nothing if the bridge sent no time zone or a wrong one. */
export function localTime(zone: string, now = new Date()): string | null {
  try {
    return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", timeZone: zone }).format(now);
  } catch {
    return null;
  }
}

/** A person's card, opened from their avatar: only what the bridge sent about them. */
export function PersonCard({ person, profile, room, trigger }: { person: PersonRef; profile?: MessagePerson; room: number; trigger: ReactNode }) {
  const router = useRouter();
  const rooms = useRooms(200);
  const name = profile?.display_name || person.display_name || participantHandle(person.source_person_id);
  const meta = (profile?.meta ?? {}) as Record<string, string>;
  const role = [profile?.title, profile?.department ? `${profile.department}${meta.dept_code ? ` (${meta.dept_code})` : ""}` : meta.dept_code].filter(Boolean).join(" · ");
  const time = meta.timezone ? localTime(meta.timezone) : null;
  const dm = (rooms.data?.rooms ?? []).find((row) => row.person === person.source_person_id && row.id !== room);
  const rows: [string, ReactNode][] = [
    ...(time ? [[t("person.localTime"), `${time} · ${meta.timezone}`] as [string, ReactNode]] : []),
    ...(meta.company || meta.location ? [[t("person.company"), [meta.company, meta.location].filter(Boolean).join(" · ")] as [string, ReactNode]] : []),
    ...(profile?.email ? [[t("person.email"), profile.email] as [string, ReactNode]] : []),
    ...(meta.employee_id ? [[t("person.employeeId"), meta.employee_id] as [string, ReactNode]] : []),
    [t("person.id"), <span key="id" className="break-all font-mono text-sm text-ink-secondary">{person.source_person_id}</span>],
  ];
  return (
    <Popover label={name} align="start" trigger={trigger}>
      <div data-testid="person-card" className="flex flex-col gap-3">
        <div className="flex items-center gap-3">
          <Avatar name={name} icon={profile?.is_bot ? "bot" : undefined} size="lg" />
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-md text-ink-primary">
              <span className="truncate">{name}</span>
              {meta.nickname && meta.nickname !== name ? <span className="shrink-0 text-sm text-ink-muted">· {meta.nickname}</span> : null}
              {profile?.is_bot ? <Badge>{t("person.bot")}</Badge> : null}
            </p>
            {role ? <p className="truncate text-sm text-ink-muted">{role}</p> : null}
          </div>
        </div>
        <dl className="flex flex-col gap-1 text-md">
          {rows.map(([label, value]) => (
            <div key={label} className="flex gap-2">
              <dt className="w-1/3 shrink-0 text-ink-muted">{label}</dt>
              <dd className="min-w-0 break-words text-ink-primary">{value}</dd>
            </div>
          ))}
        </dl>
        <div className="flex gap-2">
          {dm && !profile?.is_bot ? <Button onClick={() => router.replace(`/messages?room=${dm.id}`)}>{t("person.message")}</Button> : null}
          <Button onClick={() => void copyText(person.source_person_id)}>{t("person.copyId")}</Button>
        </div>
      </div>
    </Popover>
  );
}
