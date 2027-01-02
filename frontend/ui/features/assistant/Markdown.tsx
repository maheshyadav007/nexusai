"use client";

import { copyText } from "@/ui/client/browser";
import { desktopApi } from "@/ui/client/desktop";
import { useRouter } from "next/navigation";
import { createContext, memo, use, useState, type MouseEvent, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { Icon } from "@/ui/icons";
import { t } from "@/ui/strings";
import { tightCitations } from "@/ui/client/plainText";
import { CitationMark } from "@/ui/primitives/Citation";
import { Pressable } from "@/ui/primitives/Pressable";
import { useOpenSource } from "@/ui/features/sources/context";
import { fullHref, pageNumber } from "@/ui/features/sources/kinds";
import { useAssistantIfAny } from "./AssistantProvider";
import { chatUrl } from "./links";
import { fullChatPath } from "./newChat";
import type { MessageSource } from "./parts";

function CodeBlock({ language, children }: { language: string; children: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () =>
    void copyText(children).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), COPIED_MS);
    });
  return (
    <div className="my-3 overflow-hidden rounded-lg bg-surface-card">
      <div className="flex items-center justify-between px-4 pt-2 text-sm text-ink-muted">
        <span className="font-mono">{language}</span>
        <Pressable onClick={copy} className="inline-flex items-center gap-1 rounded-sm p-1 transition-colors duration-fast hover:text-ink-primary">
          <Icon name={copied ? "check" : "copy"} className="h-3 w-3" />
          {t(copied ? "chat.copied" : "chat.copy")}
        </Pressable>
      </div>
      <pre className="overflow-x-auto px-4 pb-3 pt-1 font-mono text-sm text-ink-primary">{children}</pre>
    </div>
  );
}

const COPIED_MS = 1500;

const textOf = (node: ReactNode): string => (Array.isArray(node) ? node.map(textOf).join("") : typeof node === "string" ? node : "");

const CITE = "#cite-";
const CitedSources = createContext<readonly MessageSource[]>([]);

/** `cite` is the source's number, and which place in it when it's cited at several: 1, or 1-2. */
function Cited({ cite }: { cite: string }) {
  const [number = "", at] = cite.split("-");
  const sources = use(CitedSources);
  const preview = useOpenSource();
  const source = sources.find((item) => String(item.n) === number);
  if (!source) return <CitationMark number={number} label={t("chat.citation", { number })} />;
  const cited = sources.filter((item) => item.n);
  const place = at ? source.places?.[Number(at) - 1] : undefined;
  const here = place ? { ...source, page: place.page } : source;
  const page = source.kind === "doc" ? pageNumber(here.page) : null;
  const title = page ? t("chat.citation.page", { title: source.title, page }) : source.title;
  const proof = place?.words ? { before: place.before ?? "", words: place.words, after: place.after ?? "" } : undefined;
  return <CitationMark number={number} title={title} proof={proof} label={t("chat.citation", { number })} href={fullHref(source)} onOpen={() => preview.open(here, cited)} onOpenFull={() => preview.openFull(source)} />;
}

const LINK = "focus-ring rounded-sm text-accent-default underline underline-offset-2";

/** A page of the app opens in the same window; from quick ask it opens in the main window. Other links open outside. */
function ChatLink({ href, children }: { href?: string; children: ReactNode }) {
  const router = useRouter();
  const assistant = useAssistantIfAny();
  // A link written around a citation leads nowhere: only its words stay.
  if (href?.includes(CITE)) return <>{children}</>;
  if (!href || !/^\/(?!\/)/.test(href)) {
    return <a href={href} target="_blank" rel="noreferrer noopener" className={LINK}>{children}</a>;
  }
  // Another chat opens where this one is.
  const chat = /^\/agent\/sessions\/([\w-]+)$/.exec(href)?.[1];
  const open = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const quick = desktopApi()?.quick;
    if (quick && window.location.pathname.startsWith("/quick")) void quick("open-in-app", href);
    else if (chat && assistant && !window.location.pathname.startsWith("/agent/sessions/")) assistant.openSession(chat);
    else router.push(chat ? fullChatPath(chat) : href);
  };
  return <a href={href} onClick={open} className={LINK}>{children}</a>;
}

const COMPONENTS: Components = {
  p: ({ children }) => <p className="my-2 first:mt-0 last:mb-0">{children}</p>,
  h1: ({ children }) => <h3 className="mb-2 mt-4 text-lg font-medium first:mt-0">{children}</h3>,
  h2: ({ children }) => <h3 className="mb-2 mt-4 text-lg font-medium first:mt-0">{children}</h3>,
  h3: ({ children }) => <h4 className="mb-1 mt-3 font-medium first:mt-0">{children}</h4>,
  h4: ({ children }) => <h4 className="mb-1 mt-3 font-medium first:mt-0">{children}</h4>,
  ul: ({ children }) => <ul className="my-2 list-disc pl-5 marker:text-ink-faint">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal pl-5 marker:text-ink-muted">{children}</ol>,
  li: ({ children }) => <li className="my-1">{children}</li>,
  strong: ({ children }) => <strong className="font-medium">{children}</strong>,
  blockquote: ({ children }) => <blockquote className="my-2 border-l-2 border-line-strong pl-3 text-ink-secondary">{children}</blockquote>,
  hr: () => <hr className="my-4 border-line-subtle" />,
  a: ({ href, children }) => (href?.startsWith(CITE) ? <Cited cite={href.slice(CITE.length)} /> : <ChatLink href={href}>{children}</ChatLink>),
  // A picture would load from wherever the model points, which could carry data out. It stays a link.
  img: ({ src, alt }) => (typeof src === "string" && src.includes(CITE) ? null : (
    <a href={typeof src === "string" ? src : undefined} target="_blank" rel="noreferrer noopener" className="focus-ring rounded-sm text-accent-default underline underline-offset-2">
      {alt || t("chat.image")}
    </a>
  )),
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto rounded-lg bg-surface-card px-4 py-1">
      <table className="w-full border-collapse text-left tabular-nums">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="py-2 pr-4 text-sm font-medium text-ink-muted">{children}</th>,
  td: ({ children }) => <td className="border-t border-line-subtle py-2 pr-4">{children}</td>,
  pre: ({ children }) => <>{children}</>,
  code: ({ className, children }) => {
    const language = /language-([\w-]+)/.exec(className ?? "")?.[1];
    const text = textOf(children);
    if (language || text.includes("\n")) return <CodeBlock language={language ?? t("chat.code")}>{text.replace(/\n$/, "")}</CodeBlock>;
    return <code className="rounded-sm bg-surface-sunken px-1 font-mono text-sm">{children}</code>;
  },
};

// Parsing is the slow part of a long chat, so the same words are parsed once.
const Parsed = memo(function Parsed({ text }: { text: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS} urlTransform={chatUrl}>
      {tightCitations(text)}
    </ReactMarkdown>
  );
});

/** The model's words. Raw HTML in them is shown as text, never run. */
/** `size` "lead" sets it as an opening line: larger, for one sentence that matters most. */
const SIZES = { body: "text-md", lead: "text-lg" } as const;
export function Markdown({ text, sources = [], size = "body" }: { text: string; sources?: readonly MessageSource[]; size?: keyof typeof SIZES }) {
  return (
    <CitedSources value={sources}>
      <div className={`break-words text-ink-primary ${SIZES[size]}`}>
        <Parsed text={text} />
      </div>
    </CitedSources>
  );
}
