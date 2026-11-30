import type { QueryClient } from "@tanstack/react-query";
import type { AppEvent, GenerationState } from "./contracts.generated";
import { INVALIDATES } from "./invalidates";

const EVENT_RECONNECT_MS = 3000;
// Events come in bursts while mail downloads. What they make stale is read again once per
// burst, a moment after it, and at least this often while it lasts, so a slow list isn't
// cancelled by each new event before it can arrive.
const EVENT_SETTLE_MS = 250;
const EVENT_MAX_WAIT_MS = 1500;


/**
 * Reads a query again. It's cancelled first because TanStack won't restart a first load when it's
 * invalidated, and that load may have read the old value just before the change.
 */
async function refresh(client: QueryClient, filters?: { queryKey: readonly string[] }) {
  await client.cancelQueries(filters);
  await client.invalidateQueries(filters);
}

type Listener = (event: AppEvent) => void;

interface StreamOptions {
  client: QueryClient;
  latestSeq: () => Promise<number>;
  url: string;
  setConnected: (connected: boolean) => void;
  notify: Listener;
  // For tests: the browser's EventSource otherwise.
  EventSourceClass?: typeof EventSource;
}

/**
 * The live connection to the backend's events. Returns a function that closes it.
 *
 * Everything is read again only when it first opens. A reconnection picks up from the last
 * event it had (the backend sends what was missed), so reading everything again then only
 * cancelled what was loading and redrew every screen, the chat included, after each blip.
 */
export function openEventStream({ client, latestSeq, url, setConnected, notify, EventSourceClass = EventSource }: StreamOptions): () => void {
  // Native reconnect covers ordinary disconnects; a proxy HTTP error can close it permanently.
  let source: EventSource | null = null;
  let cancelled = false;
  let opened = false;
  let reconnect: ReturnType<typeof setTimeout> | undefined;
  let seq: number | null = null;
  const stale = new Set<string>();
  let settle: ReturnType<typeof setTimeout> | undefined;
  let since = 0;
  const flush = () => {
    clearTimeout(settle);
    settle = undefined;
    since = 0;
    const keys = [...stale];
    stale.clear();
    for (const key of keys) void refresh(client, { queryKey: [key] });
  };
  const later = (keys: readonly string[]) => {
    if (!keys.length) return;
    for (const key of keys) stale.add(key);
    since ||= Date.now();
    clearTimeout(settle);
    settle = setTimeout(flush, Date.now() - since >= EVENT_MAX_WAIT_MS ? 0 : EVENT_SETTLE_MS);
  };
  const retry = () => {
    if (cancelled) return;
    clearTimeout(reconnect);
    reconnect = setTimeout(() => void connect(), EVENT_RECONNECT_MS);
  };
  const connect = async () => {
    try {
      seq ??= await latestSeq();
      if (cancelled) return;
      source = new EventSourceClass(`${url}?since=${seq}`);
      source.onopen = () => {
        setConnected(true);
        // Anything could have changed before the first connection opened.
        if (!opened) void refresh(client);
        opened = true;
      };
      source.onerror = () => {
        setConnected(false);
        if (source?.readyState === EventSourceClass.CLOSED) retry();
      };
      source.onmessage = (message) => {
        const event = JSON.parse(message.data as string) as AppEvent;
        seq = Math.max(seq ?? 0, event.seq);
        if (event.type === "generation.changed") {
          const state = event.payload as GenerationState;
          for (const key of [state.trace_id ? ["generation", "trace", state.trace_id] : null, state.session ? ["generation", "session", state.session] : null]) {
            if (!key) continue;
            // A snapshot taken before this event mustn't replace a newer phase when it arrives.
            void client.cancelQueries({ queryKey: key });
            client.setQueryData<GenerationState>(key, (previous) => (previous?.call_id ?? 0) > (state.call_id ?? 0) ? previous : state);
          }
        }
        // This event carries the new list and counts, so nothing has to go and ask.
        if (event.type === "semantic.changed") {
          void client.cancelQueries({ queryKey: ["semantic"] });
          client.setQueryData(["semantic"], event.payload);
          later(["jobs"]);
        }
        if (event.type === "categories.changed" && event.payload.categories) {
          void client.cancelQueries({ queryKey: ["categories"] });
          client.setQueryData(["categories"], { categories: event.payload.categories });
        }
        later(INVALIDATES[event.type] ?? []);
        notify(event);
      };
    } catch { setConnected(false); retry(); }
  };
  void connect();
  return () => {
    cancelled = true;
    clearTimeout(reconnect);
    clearTimeout(settle);
    source?.close();
  };
}

