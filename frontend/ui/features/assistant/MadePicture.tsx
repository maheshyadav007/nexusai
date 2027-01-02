"use client";

import { documentUrl } from "@/ui/client/documents";
import { documentSource } from "@/ui/features/sources/kinds";
import { useOpenSource } from "@/ui/features/sources/context";
import { Pressable } from "@/ui/primitives/Pressable";
import { t } from "@/ui/strings";

/** A picture Posty made, from the file kept in Home, never from a web address. A click opens it the
 *  way documents open. */
export function MadePicture({ picture }: { picture: string }) {
  const sources = useOpenSource();
  return (
    <Pressable aria-label={t("chat.picture.open")} title={t("chat.picture.open")} onClick={() => sources.open(documentSource(picture))} className="w-fit max-w-full overflow-hidden rounded-lg border border-line-subtle">
      {/* eslint-disable-next-line @next/next/no-img-element -- a local file of any size */}
      <img data-testid="made-picture" src={documentUrl(picture)} alt={t("chat.picture.alt")} className="block max-h-popover max-w-full" />
    </Pressable>
  );
}
