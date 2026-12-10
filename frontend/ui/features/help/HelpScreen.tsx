"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useLeadName } from "@/ui/client/home";
import { useGuide } from "@/ui/client/work";
import { useAssistant } from "@/ui/features/assistant/AssistantProvider";
import { Markdown } from "@/ui/features/assistant/Markdown";
import { EmptyState } from "@/ui/primitives/EmptyState";
import { ErrorState } from "@/ui/primitives/ErrorState";
import { ActiveMark, Rise } from "@/ui/primitives/Motion";
import { Page, SearchField } from "@/ui/primitives/Page";
import { PageHeader } from "@/ui/primitives/PageHeader";
import { Pressable } from "@/ui/primitives/Pressable";
import { Skeleton } from "@/ui/primitives/Skeleton";
import { t } from "@/ui/strings";

const slug = (path: string) => path.replace(/^pages\//, "").replace(/\.md$/, "");

/** The NexusAI guide: the pages the agents read to answer how the app works, for the person to read
 *  too (2026-12 look). The pages on the left, the chosen one on the right, as in Settings. */
export function HelpScreen() {
  const guide = useGuide();
  const chosen = useSearchParams().get("page");
  const assistant = useAssistant();
  const lead = useLeadName();
  const [query, setQuery] = useState("");
  const pages = guide.data?.pages ?? [];
  const words = query.trim().toLowerCase();
  const shown = words ? pages.filter((page) => `${page.title} ${page.description} ${page.text}`.toLowerCase().includes(words)) : pages;
  const current = pages.find((page) => slug(page.path) === chosen) ?? pages[0];
  const open = (path: string) => window.history.pushState(null, "", `/help?page=${slug(path)}`);
  return (
    <Page wide label={t("help.title")}>
      <PageHeader title={t("help.title")} summary={t("help.summary")} />
      {guide.isPending ? <Skeleton className="h-7 w-full" /> : null}
      {guide.isError ? <ErrorState title={t("help.error")} onRetry={() => void guide.refetch()} /> : null}
      {guide.isSuccess && !pages.length ? <EmptyState icon="info" title={t("help.empty")} /> : null}
      {current ? (
        <div className="flex flex-col items-stretch gap-0 lg:flex-row lg:items-start">
          <nav aria-label={t("help.pages")} className="flex shrink-0 flex-col gap-4 p-3 lg:sticky lg:top-0 lg:w-rail-wide">
            <SearchField label={t("help.search")} placeholder={t("settings.search.short")} value={query} onChange={setQuery} />
            <ul className="flex flex-wrap gap-px lg:flex-col">
              {shown.map((page) => (
                <li key={page.path}>
                  <Pressable
                    data-testid="help-page"
                    aria-current={page.path === current.path ? "page" : undefined}
                    onClick={() => open(page.path)}
                    className={`focus-ring relative block w-full rounded-md px-3 py-1 text-left text-md transition-colors duration-fast ${page.path === current.path ? "font-medium text-ink-primary" : "text-ink-secondary hover:bg-hover hover:text-ink-primary"}`}
                  >
                    {page.path === current.path ? <ActiveMark group="help-active" /> : null}
                    <span className="relative">{page.title}</span>
                  </Pressable>
                </li>
              ))}
              {!shown.length ? <li className="px-3 py-1 text-sm text-ink-muted">{t("settings.search.none")}</li> : null}
            </ul>
          </nav>
          <Rise key={current.path} as="article" className="min-w-0 max-w-reading flex-1 lg:pl-6">
            <h2 className="text-xl font-medium text-ink-primary">{current.title}</h2>
            <p className="mb-5 mt-1 text-md text-ink-secondary">{current.description}</p>
            {/* The page's own top heading is its title, shown just above. */}
            <Markdown text={current.text.replace(/^# .*\n+/, "")} />
            <p className="mt-6 text-sm text-ink-muted">
              {t("help.ask", { agent: lead })}{" "}
              <Pressable onClick={() => assistant.setOpen(true)} className="focus-ring rounded-sm text-ink-primary underline underline-offset-2">{t("help.askAction", { agent: lead })}</Pressable>
            </p>
          </Rise>
        </div>
      ) : null}
    </Page>
  );
}
