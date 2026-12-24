"use client";

import { useEffect, useState } from "react";

export const isoDay = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

/** The moment, moving on with each minute, for a line that marks now. */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setTimeout(() => setNow(Date.now()), 60_000 - (now % 60_000));
    return () => window.clearTimeout(timer);
  }, [now]);
  return now;
}
