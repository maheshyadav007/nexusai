"use client";

import { useEffect, useRef, type RefObject } from "react";
import { useAssistantIfAny } from "./AssistantProvider";

/** Something was put in the box from the page: the cursor goes there, since the next thing is to ask. */
export function useFocusOnAdd(box: RefObject<HTMLElement | null>) {
  const added = useAssistantIfAny()?.added;
  const before = useRef(added);
  useEffect(() => {
    if (before.current !== added) box.current?.focus();
    before.current = added;
  }, [added, box]);
}
