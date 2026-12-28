"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { ConnectMcpConnection, McpConnections, UpdateMcpConnection } from "./contracts.generated";
import { useHomeReady } from "./home";

const CONNECTIONS = ["mcp-connections"];
const SETUP = ["mcp-setup"];

/** The other agents that read through NexusAI (docs/NEXUSAI_MCP_PLAN.md). */
export function useMcpConnections() {
  const ready = useHomeReady();
  return useQuery({ queryKey: CONNECTIONS, queryFn: () => query("mcp.connections", {}), enabled: ready });
}

export function useMcpCalls(connection: number) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["mcp-calls", connection], queryFn: () => query("mcp.calls", { connection }), enabled: ready });
}

/** What to paste into the other agent. It holds the key, so it isn't kept once it's off the screen. */
export function useMcpSetup(id: number) {
  const ready = useHomeReady();
  return useQuery({ queryKey: [...SETUP, id], queryFn: () => query("mcp.setup", { id }), enabled: ready, gcTime: 0 });
}

/** One more, with the usual limits and a name to change. It has no key yet. */
export function usePrepareMcpConnection() {
  const client = useQueryClient();
  return useMutation({ mutationFn: () => command("mcp.prepare", {}), onSuccess: () => client.invalidateQueries({ queryKey: CONNECTIONS }) });
}

export function useConnectMcpConnection() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: ConnectMcpConnection) => command("mcp.connect", input),
    // The answer holds the key, so it isn't kept once it's been copied.
    gcTime: 0,
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: CONNECTIONS }), client.invalidateQueries({ queryKey: SETUP })]),
  });
}

/** Shown at once, and sent one at a time, so quick ticks can't overtake each other. */
export function useUpdateMcpConnection() {
  const client = useQueryClient();
  return useMutation({
    mutationKey: CONNECTIONS,
    scope: { id: "mcp-update" },
    mutationFn: (input: UpdateMcpConnection) => command("mcp.update", input),
    onMutate: async (input) => {
      await client.cancelQueries({ queryKey: CONNECTIONS });
      client.setQueryData<McpConnections>(CONNECTIONS, (now) => now && { connections: now.connections.map((item) => (item.id === input.id ? ({ ...item, ...input } as typeof item) : item)) });
    },
    onSettled: () => {
      if (client.isMutating({ mutationKey: CONNECTIONS }) === 1) return Promise.all([client.invalidateQueries({ queryKey: CONNECTIONS }), client.invalidateQueries({ queryKey: SETUP })]);
    },
  });
}

export function useRemoveMcpConnection() {
  const client = useQueryClient();
  return useMutation({ mutationFn: (id: number) => command("mcp.remove", { id }), onSuccess: (left) => client.setQueryData(CONNECTIONS, left) });
}
