"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { ModelStatus, ProviderList, ProviderRow } from "./contracts.generated";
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
  return useQuery({
    queryKey: ["models", "providers"],
    queryFn: () => query("models.providers", {}),
    enabled: ready,
    // While a CLI is signing in, look every two seconds so the row changes as soon as it's done.
    refetchInterval: (current) => (current.state.data?.providers.some((row) => row.sign_in?.state === "waiting") ? 2000 : false),
  });
}

type Cli = "claude-cli" | "gemini";

function useProviderCommand<I>(run: (input: I) => Promise<ProviderList>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: (list) => client.setQueryData(["models", "providers"], list) });
}

/** Claude Code's or Gemini's SSO sign-in, started from Settings. */
export const useCliSignIn = () => useProviderCommand((provider: Cli) => command("models.cli.signIn", { provider }));
export const useCliCode = () => useProviderCommand((input: { provider: Cli; code: string }) => command("models.cli.code", input));
export const useCliCancel = () => useProviderCommand((provider: Cli) => command("models.cli.cancel", { provider }));
export const useCliSignOut = () => useProviderCommand((provider: Cli) => command("models.cli.signOut", { provider }));
export const useCliTerminal = () => useProviderCommand((provider: Cli) => command("models.cli.terminal", { provider }));

/** Makes one provider, and one of its models, the default. */
export function useSaveDefaultModel() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { provider: ProviderRow["id"]; model: string | null; effort?: string | null }) => command("models.default.save", input),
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
