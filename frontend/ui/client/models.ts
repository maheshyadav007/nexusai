"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { ModelStatus, ProviderRow } from "./contracts.generated";
import { useHomeReady } from "./home";

export function useModelStatus() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["models"], queryFn: () => query("models.status", {}), enabled: ready });
}

export function useAvailableModels(enabled: boolean) {
  return useQuery({ queryKey: ["models-available"], queryFn: () => query("models.list", {}), enabled });
}

function useStatusCommand<T>(run: (input: T) => Promise<ModelStatus>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: (status) => client.setQueryData(["models"], status),
  });
}

export const useStartLogin = () => useStatusCommand(() => command("models.login.start", {}));
export const useCancelLogin = () => useStatusCommand(() => command("models.login.cancel", {}));
export const useDisconnect = () => useStatusCommand(() => command("models.disconnect", {}));
export const useSelectModel = () => useStatusCommand((model: string) => command("models.select", { model }));

export function useTestModel() {
  return useMutation({ mutationFn: (prompt: string) => command("models.test", { prompt }) });
}

/** Every provider on Settings › Models, with whether it can be used now (TODO 29). */
export function useProviders() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["models", "providers"], queryFn: () => query("models.providers", {}), enabled: ready });
}

/** Makes one provider, and one of its models, the default. */
export function useSaveDefaultModel() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { provider: ProviderRow["id"]; model: string | null }) => command("models.default.save", input),
    onSuccess: (list) => {
      client.setQueryData(["models", "providers"], list);
      void client.invalidateQueries({ queryKey: ["models"] });
    },
  });
}

/** Sends a short test to one provider's model, or the default. Only the typed text goes. */
export function useCheckModel() {
  return useMutation({ mutationFn: (input: { prompt: string; model?: string }) => command("models.test", input) });
}

/** One agent's model, or back to the default (null). */
export function useSetAgentModel() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { id: string; model: string | null }) => command("agent.setModel", input),
    onSuccess: (list) => client.setQueryData(["agent-cards"], list),
  });
}
