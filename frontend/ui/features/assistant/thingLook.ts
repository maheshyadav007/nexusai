import { documentUrl } from "@/ui/client/documents";
import { nameAndType } from "@/ui/features/documents/fileList";
import type { ThingLook } from "@/ui/primitives/ThingTile";
import type { Attached } from "@/ui/shell/things";
import { t, type StringKey } from "@/ui/strings";

/** What the message box names a pasted picture, so its tile can say it was pasted. */
export const PASTED = /^Pasted screenshot /;
const PICTURES = new Set(["PNG", "JPG", "JPEG", "GIF", "WEBP", "BMP", "SVG", "AVIF"]);
const TABLES = new Set(["XLSX", "XLS", "XLSM", "CSV", "TSV", "ODS"]);
const TYPES: Readonly<Record<string, StringKey>> = { XLSX: "search.type.excel", XLS: "search.type.excel", XLSM: "search.type.excel", DOCX: "search.type.word", DOC: "search.type.word", PPTX: "search.type.powerpoint", PPT: "search.type.powerpoint" };

export const partsOf = (ref: string): [kind: string, value: string] => {
  const at = ref.indexOf(":");
  return [ref.slice(0, at), ref.slice(at + 1)];
};

/** Mail is "thread:12" in the box and "mail:12" where an answer cites it. */
export const isMail = (kind: string) => kind === "thread" || kind === "mail";

export function siteOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

/** The web pages in what was pasted, when it's nothing but links. */
export function linksIn(text: string): string[] {
  const words = text.trim().split(/\s+/);
  return words.every((word) => /^https?:\/\/[^\s/]+\S*$/i.test(word) && URL.canParse(word)) ? [...new Set(words)] : [];
}

/** How a thing beside a message shows: its picture or icon, its name, and who or where it's from. */
export function lookOf(item: Attached): { look: ThingLook; title: string; detail: string } {
  const [kind, value] = partsOf(item.ref);
  if (kind === "document") {
    const { name, type } = nameAndType(item.label);
    if (PASTED.test(item.label)) return { look: { kind: "picture", src: documentUrl(value) }, title: t("chat.attach.screenshot"), detail: t("chat.attach.pasted") };
    const known = TYPES[type];
    const said = known ? t(known) : type || t("chat.attach.kind.document");
    return { look: PICTURES.has(type) ? { kind: "picture", src: documentUrl(value) } : { kind: TABLES.has(type) ? "table" : "page" }, title: name, detail: value.startsWith("u:") ? t("chat.attach.uploaded", { type: said }) : said };
  }
  if (isMail(kind)) return { look: { kind: "icon", icon: "readByAi" }, title: item.label, detail: item.detail || t("chat.attach.kind.mail") };
  if (kind === "room") return { look: { kind: "icon", icon: "chat" }, title: item.label, detail: item.detail || t("nav.messages") };
  if (kind === "link") return { look: { kind: "icon", icon: "globe" }, title: item.label, detail: siteOf(value) };
  if (kind === "matter") return { look: { kind: "icon", icon: "today" }, title: item.label, detail: t("chat.attach.kind.matter") };
  if (kind === "task") return { look: { kind: "icon", icon: "tasks" }, title: item.label, detail: t("chat.attach.kind.task") };
  if (kind === "person") return { look: { kind: "icon", icon: "person" }, title: item.label, detail: t("chat.attach.kind.person") };
  return { look: { kind: "icon", icon: "note" }, title: item.label, detail: "" };
}
