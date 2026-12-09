"use client";

import { useCategories } from "@/ui/client/mail";
import { ButtonLink } from "@/ui/primitives/Button";
import { Card } from "@/ui/primitives/Card";
import { FOLDERS_HREF } from "@/ui/shell/customMail";
import { t, tn } from "@/ui/strings";

/** Folders have one home, the Folders page (2026-12-10); Settings only points there. */
export function CategorySettings() {
  const categories = useCategories();
  const count = (categories.data?.categories ?? []).filter((item) => !item.proposed).length;
  return (
    <Card title={t("nav.categories")} description={t("categories.description")} aside={<ButtonLink href={FOLDERS_HREF}>{t("menu.manageFolders")}</ButtonLink>}>
      <p className="text-md tabular-nums text-ink-secondary">{categories.data ? tn("folders.settings.count", count) : null}</p>
    </Card>
  );
}
