"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { AddMcpConnection, McpConnections, UpdateMcpConnection } from "./contracts.generated";
import { useHomeReady } from "./home";

const CONNECTIONS = ["mcp-connections"];

/** The other agents that read through NexusAI (docs/NEXUSAI_MCP_PLAN.md). */
export function useMcpConnections() {
  const ready = useHomeReady();
  return useQuery({ queryKey: CONNECTIONS, queryFn: () => query("mcp.connections", {}), enabled: ready });
}

export function useMcpCalls(connection: number) {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["mcp-calls", connection], queryFn: () => query("mcp.calls", { connection }), enabled: ready });
}

export function useAddMcpConnection() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: AddMcpConnection) => command("mcp.add", input),
    // The answer holds the key, so it isn't kept once the sheet is gone.
    gcTime: 0,
    onSuccess: () => client.invalidateQueries({ queryKey: CONNECTIONS }),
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
      if (client.isMutating({ mutationKey: CONNECTIONS }) === 1) return client.invalidateQueries({ queryKey: CONNECTIONS });
    },
  });
}

export function useRemoveMcpConnection() {
  const client = useQueryClient();
  return useMutation({ mutationFn: (id: number) => command("mcp.remove", { id }), onSuccess: (left) => client.setQueryData(CONNECTIONS, left) });
}
