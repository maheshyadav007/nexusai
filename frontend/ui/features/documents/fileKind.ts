import type { IconName } from "@/ui/icons";

// A file's icon says what's in it, by the end of its name. Anything not listed is plain text.
const KINDS: Readonly<Record<string, IconName>> = {
  png: "fileImage", jpg: "fileImage", jpeg: "fileImage", gif: "fileImage", webp: "fileImage", heic: "fileImage", svg: "fileImage",
  xls: "fileTable", xlsx: "fileTable", csv: "fileTable", tsv: "fileTable", numbers: "fileTable", ods: "fileTable",
  html: "fileCode", htm: "fileCode", json: "fileCode", xml: "fileCode", js: "fileCode", ts: "fileCode", py: "fileCode",
  zip: "fileArchive", rar: "fileArchive", "7z": "fileArchive", gz: "fileArchive", tar: "fileArchive",
};

export function fileIcon(name: string): IconName {
  const dot = name.lastIndexOf(".");
  return (dot > 0 && KINDS[name.slice(dot + 1).toLowerCase()]) || "fileText";
}
