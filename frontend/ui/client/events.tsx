"use client";

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { EVENTS_URL, latestSeq } from "./api";
import { openEventStream } from "./eventStream";
import type { AppEvent } from "./contracts.generated";
import { useHomeStatus } from "./home";


type Listener = (event: AppEvent) => void;

interface EventsValue {
  connected: boolean;
  subscribe: (listener: Listener) => () => void;
}

const EventsContext = createContext<EventsValue | null>(null);

export function EventsProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const listeners = useRef(new Set<Listener>());
  const [connected, setConnected] = useState(true);
  const home = useHomeStatus();
  // Events need an open Home. Until then, the only question is whether the backend answers.
  const ready = home.data?.state === "ready";
  const reachable = !home.isError;

  useEffect(() => {
    if (!ready) {
      setConnected(reachable);
      return;
    }
    return openEventStream({
      client,
      latestSeq,
      url: EVENTS_URL,
      setConnected,
      notify: (event) => { for (const listener of listeners.current) listener(event); },
    });
  }, [client, ready, reachable]);

  const subscribe = useCallback((listener: Listener) => {
    listeners.current.add(listener);
    return () => void listeners.current.delete(listener);
  }, []);

  return <EventsContext.Provider value={{ connected, subscribe }}>{children}</EventsContext.Provider>;
}

export function useEvents(): EventsValue {
  const value = useContext(EventsContext);
  if (!value) throw new Error("useEvents must be used inside EventsProvider");
  return value;
}
