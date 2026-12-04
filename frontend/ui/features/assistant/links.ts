import { defaultUrlTransform } from "react-markdown";

/** A file on this computer as a model writes it (file://…, /Users/…, C:\…), or null for anything else. */
export function localFilePath(href: string): string | null {
  if (/^file:/i.test(href)) {
    try {
      const path = decodeURIComponent(new URL(href).pathname);
      return /^\/[A-Za-z]:\//.test(path) ? path.slice(1) : path;
    } catch {
      return null;
    }
  }
  if (!/^(\/(Users|home|Volumes)\/|[A-Za-z]:[\\/])/.test(href)) return null;
  try {
    return decodeURIComponent(href);
  } catch {
    return href;
  }
}

/** Where a link in a reply goes. A file on this computer opens in NexusAI's reader, which shows only what's
 *  under Home; anything else keeps react-markdown's safe default, which drops scripts and file addresses. */
export function chatUrl(href: string): string {
  const path = localFilePath(href);
  return path ? `/documents/view?path=${encodeURIComponent(path)}` : defaultUrlTransform(href);
}
