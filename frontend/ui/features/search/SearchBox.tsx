"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useDocuments } from "@/ui/client/documents";
import { useSearch } from "@/ui/client/mail";
import { useOpenSource } from "@/ui/features/sources/context";
import { documentSource } from "@/ui/features/sources/kinds";
import { Highlight } from "./SearchFilters";
import { clearSearches, forgetSearch, recentSearches, rememberSearch } from "./recent";
import { Button } from "@/ui/primitives/Button";
import { IconButton } from "@/ui/primitives/IconButton";
import { Icon } from "@/ui/icons";
import { Dialog } from "@/ui/primitives/Dialog";
import { useSidebarCollapsed } from "@/ui/shell/NavSidebar";
import { Input } from "@/ui/primitives/Input";
import { Kbd } from "@/ui/primitives/Kbd";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";

const MAIL_SHOWN = 6;
const DOCUMENTS_SHOWN = 5;
const SETTLE_MS = 180;
// Search words worth knowing, one click each into the box.
const TRY = ["from:", "has:attachment", "is:unread", "is:starred"];

interface Result {
  id: string;
  label: string;
  detail: string;
  icon: "inbox" | "documents" | "search";
  go: () => void;
  forget?: () => void;
}

function Palette({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const sources = useOpenSource();
  const [text, setText] = useState("");
  const [settled, setSettled] = useState("");
  const [index, setIndex] = useState(0);
  const [, setForgotten] = useState(0);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(text.trim()), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [text]);
  const mail = useSearch({ query: settled, limit: MAIL_SHOWN }, Boolean(settled));
  const documents = useDocuments({ query: settled, limit: DOCUMENTS_SHOWN }, Boolean(settled));
  const finish = (go: () => void) => {
    if (text.trim()) rememberSearch(text.trim());
    onClose();
    go();
  };
  const openPage = () => router.push(`/search?q=${encodeURIComponent(text.trim())}`);
  const mailRows: Result[] = (mail.data?.hits ?? []).map((hit) => ({ id: `t${hit.thread.id}`, label: hit.thread.subject || t("mail.noSubject"), detail: hit.thread.sender_name ?? hit.thread.participants[0] ?? "", icon: "inbox", go: () => router.push(`/search/${hit.thread.id}?${new URLSearchParams({ q: settled, in: "mail" })}`) }));
  const documentRows: Result[] = (documents.data?.documents ?? []).map((row) => ({ id: `d${row.key}`, label: row.name, detail: row.place ?? "", icon: "documents", go: () => sources.open(documentSource(row.key)) }));
  const recents: Result[] = text ? [] : recentSearches().map((item) => ({ id: `r${item}`, label: item, detail: "", icon: "search", go: () => router.push(`/search?q=${encodeURIComponent(item)}`), forget: () => { forgetSearch(item); setForgotten((n) => n + 1); } }));
  const all = [...recents, ...mailRows, ...documentRows];
  const chosen = Math.min(index, Math.max(all.length - 1, 0));
  const group = (title: string, rows: readonly Result[], offset: number, clear?: () => void) => (rows.length ? (
    <section aria-label={title}>
      <div className="flex items-center justify-between px-3 py-1">
        <h3 className="text-sm text-ink-muted">{title}</h3>
        {clear ? <Button variant="quiet" onClick={clear}>{t("search.recent.clear")}</Button> : null}
      </div>
      <ul>
        {rows.map((row, position) => (
          <li key={row.id} data-testid="palette-result" className="group/row relative">
            <Pressable onClick={() => finish(row.go)} className={`focus-ring flex w-full items-center gap-3 rounded-md px-3 py-2 text-left ${offset + position === chosen ? "bg-selected" : ""}`}>
              <Icon name={row.icon} className="h-4 w-4 shrink-0 text-ink-muted" />
              <span className="min-w-0 flex-1 truncate text-md text-ink-primary"><Highlight text={row.label} words={settled} /></span>
              {row.detail ? <span className="w-1/4 shrink-0 truncate text-right text-sm text-ink-muted">{row.detail}</span> : null}
            </Pressable>
            {row.forget ? <IconButton icon="close" label={t("search.recent.remove", { search: row.label })} onClick={row.forget} size="inline" className="absolute right-1 top-1 opacity-0 transition-opacity duration-fast focus-visible:opacity-100 group-hover/row:opacity-100" /> : null}
          </li>
        ))}
      </ul>
    </section>
  ) : null);
  return (
    <Dialog title={t("search.title")} shape="palette" open onOpenChange={(open) => (open ? null : onClose())}>
      <div className="flex min-h-0 flex-col gap-2">
        <Input
          autoFocus
          type="search"
          aria-label={t("search.label")}
          placeholder={t("search.placeholder")}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setIndex(0);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") {
              event.preventDefault();
              setIndex(Math.min(chosen + 1, all.length - 1));
            } else if (event.key === "ArrowUp") {
              event.preventDefault();
              setIndex(Math.max(chosen - 1, 0));
            } else if (event.key === "Enter") {
              event.preventDefault();
              const row = settled === text.trim() && index > 0 ? all[chosen] : undefined;
              if (row) finish(row.go);
              else if (text.trim()) finish(openPage);
            }
          }}
        />
        <div className="min-h-0 overflow-y-auto">
          {group(t("search.recent"), recents, 0, () => { clearSearches(); setForgotten((n) => n + 1); })}
          {text ? null : (
            <section aria-label={t("search.try")} className="flex flex-wrap items-center gap-1 px-3 py-2">
              <h3 className="mr-2 text-sm text-ink-muted">{t("search.try")}</h3>
              {TRY.map((word) => <Button key={word} variant="quiet" onClick={() => setText(`${word}${word.endsWith(":") ? "" : " "}`)}>{word}</Button>)}
            </section>
          )}
          {group(t("search.in.mail"), mailRows, recents.length)}
          {group(t("search.in.documents"), documentRows, recents.length + mailRows.length)}
          {settled && !all.length && !mail.isPending ? <p className="px-3 py-4 text-md text-ink-muted">{t("search.none")}</p> : null}
        </div>
        {text.trim() ? (
          <Pressable data-testid="palette-all" onClick={() => finish(openPage)} className="focus-ring rounded-md px-3 py-2 text-left text-md text-accent-default">{t("search.seeAll")}</Pressable>
        ) : null}
      </div>
    </Dialog>
  );
}

/** Looks like a search field at the top of the sidebar, always in view, and opens instant results
 *  in the centre of the window. Also on Cmd or Ctrl K. In the narrow rail it is just the icon. */
export function SearchBox() {
  const [open, setOpen] = useState(false);
  const rail = useSidebarCollapsed();
  const [onMac, setOnMac] = useState(false);
  useEffect(() => setOnMac(/mac/i.test(navigator.platform)), []);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <div role="search" className="min-w-0 flex-1">
      {rail ? (
        <Pressable data-testid="search-open" aria-label={t("search.placeholder")} onClick={() => setOpen(true)} className="focus-ring press-text flex w-full justify-center rounded-md py-1 text-ink-primary transition-colors duration-fast hover:bg-hover">
          <Icon name="search" />
        </Pressable>
      ) : (
        <Pressable data-testid="search-open" onClick={() => setOpen(true)} className="focus-ring flex h-control w-full items-center gap-2 rounded-md border border-line-subtle bg-surface-page px-3 text-left text-md text-ink-muted transition-colors duration-fast hover:bg-hover">
          <Icon name="search" className="h-4 w-4 shrink-0" />
          <span className="min-w-0 flex-1 truncate">{t("search.box")}</span>
          <Kbd>{t(onMac ? "search.shortcut.mac" : "search.shortcut")}</Kbd>
        </Pressable>
      )}
      {open ? <Palette onClose={() => setOpen(false)} /> : null}
    </div>
  );
}
