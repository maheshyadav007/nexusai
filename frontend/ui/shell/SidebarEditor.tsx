"use client";

import { useLeadName } from "@/ui/client/home";
import { useState } from "react";
import { useCategories, useReorderCategories } from "@/ui/client/mail";
import { useResetSidebar, useSidebar, useUpdateSidebar } from "@/ui/client/settings";
import type { SidebarLayout } from "@/ui/client/contracts.generated";
import { Button } from "@/ui/primitives/Button";
import { Dialog } from "@/ui/primitives/Dialog";
import { IconButton } from "@/ui/primitives/IconButton";
import { ScrollArea } from "@/ui/primitives/ScrollArea";
import { Sortable } from "@/ui/primitives/Sortable";
import { Switch } from "@/ui/primitives/Switch";
import { t } from "@/ui/strings";
import { customCategories, keptFromAi } from "./customMail";
import { useHiddenFolders } from "./hiddenFolders";
import { NAV_SECTIONS } from "./nav";
import { arrange } from "./sidebarLayout";

export function SidebarEditor() {
  const [open, setOpen] = useState(false);
  const layout = useSidebar();
  const update = useUpdateSidebar();
  const reset = useResetSidebar();
  // The lead agent's section is named after it, as in the sidebar.
  const agent = useLeadName();
  const sections = arrange(NAV_SECTIONS, layout.data);
  const base: SidebarLayout = layout.data ?? { sections: [], items: {}, hidden: [] };
  const hidden = base.hidden ?? [];
  const setHidden = (id: string, hide: boolean) => update.mutate({ ...base, hidden: hide ? [...hidden, id] : hidden.filter((entry) => entry !== id) });
  return (
    <Dialog title={t("sidebar.editor.title")} description={t("sidebar.editor.description")} shape="drawer" open={open} onOpenChange={setOpen} trigger={<IconButton icon="customize" label={t("sidebar.editor.title")} />}>
      <ScrollArea className="h-drawer">
        <Sortable
          label={t("sidebar.editor.sections")}
          items={sections.map((section) => ({
            id: section.id,
            label: t(section.label, { agent }),
            content: (
              <div className="flex flex-col gap-2 py-2">
                <Switch label={t(section.label, { agent })} checked={!section.hidden} onChange={(show) => setHidden(section.id, !show)} />
                {section.hidden ? null : (
                  <Sortable
                    label={t(section.label, { agent })}
                    items={section.items.map((item) => ({
                      id: item.id,
                      label: t(item.label, { agent }),
                      content: <Switch label={t(item.label, { agent })} checked={!item.hidden} onChange={(show) => setHidden(item.id, !show)} />,
                    }))}
                    onReorder={(ids) => update.mutate({ ...base, items: { ...base.items, [section.id]: ids } })}
                  />
                )}
              </div>
            ),
          }))}
          onReorder={(ids) => update.mutate({ ...base, sections: ids })}
        />
        <FolderChoices />
      </ScrollArea>
      <div className="mt-4">
        <Button loading={reset.isPending} onClick={() => reset.mutate(undefined)}>
          {t("sidebar.editor.reset")}
        </Button>
      </div>
    </Dialog>
  );
}

/** Which of the person's folders the sidebar shows, and in what order, for each of its two
 *  groups. A hidden one keeps its mail and rules, and shows under "Show all". */
function FolderChoices() {
  const lead = useLeadName();
  const categories = useCategories();
  const reorder = useReorderCategories();
  const { hidden, setHidden } = useHiddenFolders();
  const all = customCategories(categories.data?.categories ?? []);
  if (!all.length) return null;
  // One group's new order, with every other folder where it was.
  const order = (group: readonly string[], ids: readonly string[]) => {
    const names = (categories.data?.categories ?? []).map((item) => item.name);
    const slots = names.map((name, index) => (group.includes(name) ? index : -1)).filter((index) => index >= 0);
    const next = [...names];
    slots.forEach((slot, at) => { next[slot] = ids[at] as string; });
    reorder.mutate(next);
  };
  const group = (label: string, rows: typeof all) => rows.length ? (
    <div className="flex flex-col gap-2 py-2">
      <p className="text-sm font-medium text-ink-secondary">{label}</p>
      <Sortable
        label={label}
        items={rows.map((item) => ({ id: item.name, label: item.name, content: <Switch label={item.name} checked={!hidden.has(item.name)} onChange={(show) => setHidden(item.name, !show)} /> }))}
        onReorder={(ids) => order(rows.map((item) => item.name), ids)}
      />
    </div>
  ) : null;
  return (
    <section aria-label={t("sidebar.editor.folders")} data-testid="sidebar-folders" className="mt-4 flex flex-col gap-1 border-t border-line-subtle pt-4">
      <p className="text-sm text-ink-muted">{t("sidebar.editor.folders.note")}</p>
      {group(t("nav.home.inbox", { agent: lead }), all.filter((item) => !keptFromAi(item)))}
      {group(t("nav.home.kept"), all.filter(keptFromAi))}
    </section>
  );
}
