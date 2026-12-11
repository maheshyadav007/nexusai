"use client";

import { useState } from "react";
import type { GetSubjectTags } from "@/ui/client/contracts.generated";
import { useSubjectTags } from "@/ui/client/mail";
import { Icon } from "@/ui/icons";
import { Button } from "@/ui/primitives/Button";
import { Input } from "@/ui/primitives/Input";
import { Popover } from "@/ui/primitives/Popover";
import { Pressable } from "@/ui/primitives/Pressable";
import { ROW_SIZE } from "@/ui/primitives/rowSize";
import { SheetOption } from "@/ui/primitives/StepSheet";
import { t } from "@/ui/strings";

// More than this many tags and the list gets a box to find one.
const FIND_FROM = 8;

/** The search words for the ticked tags: any of them (ML-15). Quoted, so a tag with a space works. */
export const tagOperators = (tags: ReadonlySet<string>) => [...tags].map((tag) => `tag:"${tag.replace(/"/g, "")}"`);

/** The list, asked for only while it's open. */
function TagList({ scope, picked, onChange }: { scope: GetSubjectTags; picked: ReadonlySet<string>; onChange: (next: ReadonlySet<string>) => void }) {
  const tags = useSubjectTags(scope).data?.tags ?? [];
  const [find, setFind] = useState("");
  const shown = tags.filter((item) => item.tag.toLocaleLowerCase().includes(find.trim().toLocaleLowerCase()));
  const flip = (tag: string) => {
    const next = new Set(picked);
    if (!next.delete(tag)) next.add(tag);
    onChange(next);
  };
  return (
    <div className="flex flex-col">
      {tags.length > FIND_FROM ? <div className="p-1"><Input type="search" aria-label={t("mail.filter.tagsFind")} placeholder={t("mail.filter.tagsFind")} value={find} onChange={(event) => setFind(event.target.value)} /></div> : null}
      {tags.length ? (
        <div role="group" aria-label={t("mail.filter.tags")} className="flex flex-col">
          {shown.map((item) => <SheetOption key={item.tag} multiple picked={picked.has(item.tag)} onPick={() => flip(item.tag)} label={item.tag} note={item.count.toLocaleString()} />)}
        </div>
      ) : <p className="px-3 py-2 text-sm text-ink-muted">{t("mail.filter.tagsNone")}</p>}
      {picked.size ? (
        <>
          <div className="mx-1 my-1 h-px shrink-0 bg-line-subtle" />
          <Pressable className={`focus-ring flex items-center rounded-md text-left text-ink-muted transition-colors duration-fast hover:bg-hover hover:text-ink-primary ${ROW_SIZE}`} onClick={() => onChange(new Set())}>{t("mail.filter.tagsClearAll")}</Pressable>
        </>
      ) : null}
    </div>
  );
}

/** Tags ▾ in a folder's filter: tick the [tags] its subjects carry; mail with any of them shows. */
export function TagFilter({ scope, picked, onChange, className }: { scope: GetSubjectTags; picked: ReadonlySet<string>; onChange: (next: ReadonlySet<string>) => void; className: string }) {
  const [open, setOpen] = useState(false);
  return (
    // Clearing is inside the list (Clear), so the chips keep one line under the field.
    <Popover open={open} onOpenChange={setOpen} align="start" size="pick" label={t("mail.filter.tags")} trigger={(
      <Button variant="quiet" aria-expanded={open} className={`${className} gap-1 ${picked.size ? "bg-selected text-ink-primary" : ""}`}>
        {picked.size ? t("mail.filter.tagsPicked", { count: picked.size }) : t("mail.filter.tags")}
        <Icon name="chevronDown" aria-hidden className="h-3 w-3" />
      </Button>
    )}>
      {open ? <TagList scope={scope} picked={picked} onChange={onChange} /> : null}
    </Popover>
  );
}
