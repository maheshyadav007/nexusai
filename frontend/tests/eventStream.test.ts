import { describe, expect, it, vi } from "vitest";
import type { QueryClient } from "@tanstack/react-query";
import { openEventStream } from "../ui/client/eventStream";

class FakeSource {
  static CLOSED = 2;
  static made: FakeSource[] = [];
  readyState = 1;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onmessage: ((message: { data: string }) => void) | null = null;
  constructor(public url: string) { FakeSource.made.push(this); }
  close() { this.readyState = FakeSource.CLOSED; }
}

function fakeClient() {
  return { cancelQueries: vi.fn(async () => {}), invalidateQueries: vi.fn(async () => {}), setQueryData: vi.fn() };
}

describe("the live event connection", () => {
  // Bug, 2026-11-30: every reconnection read every query again, which redrew every screen (the
  // chat included) after any network blip or wake from sleep. The backend sends what was missed.
  it("reads everything again only when it first opens", async () => {
    vi.useFakeTimers();
    FakeSource.made = [];
    const client = fakeClient();
    const close = openEventStream({
      client: client as unknown as QueryClient,
      latestSeq: async () => 7,
      url: "/api/events",
      setConnected: () => {},
      notify: () => {},
      EventSourceClass: FakeSource as unknown as typeof EventSource,
    });
    await vi.waitFor(() => expect(FakeSource.made).toHaveLength(1));
    const first = FakeSource.made[0]!;
    first.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(client.invalidateQueries).toHaveBeenCalledTimes(1);

    // The browser reconnects by itself, and later the connection is lost for good.
    first.onmessage?.({ data: JSON.stringify({ seq: 9, type: "nothing.known", payload: {} }) });
    first.onopen?.();
    first.readyState = FakeSource.CLOSED;
    first.onerror?.();
    await vi.advanceTimersByTimeAsync(5000);
    expect(FakeSource.made).toHaveLength(2);
    // It picks up after the last event it had.
    const second = FakeSource.made[1]!;
    expect(second.url).toBe("/api/events?since=9");
    second.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(client.invalidateQueries).toHaveBeenCalledTimes(1);
    close();
    vi.useRealTimers();
  });
});
