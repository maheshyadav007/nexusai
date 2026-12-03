"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { command, query } from "./api";
import type { AddConnector, BuiltIns, Connectors, GitHubAccount, SetConnectorEnabled, TestConnector } from "./contracts.generated";
import { useHomeReady } from "./home";

export function useConnectors() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["connectors"], queryFn: () => query("connectors.list", {}), enabled: ready });
}

function useConnectorCommand<T>(run: (input: T) => Promise<Connectors>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: (connectors) => client.setQueryData(["connectors"], connectors) });
}

export const useTestConnector = () => useMutation({ mutationFn: (input: TestConnector) => command("connectors.test", input) });
export const useAddConnector = () => useConnectorCommand((input: AddConnector) => command("connectors.add", input));
export const useRefreshConnector = () => useConnectorCommand((id: string) => command("connectors.refresh", { id }));
export const useApproveConnector = () => useConnectorCommand((id: string) => command("connectors.approve", { id }));
export const useRemoveConnector = () => useConnectorCommand((id: string) => command("connectors.remove", { id }));
export const useSetConnectorEnabled = () => useConnectorCommand((input: SetConnectorEnabled) => command("connectors.setEnabled", input));

/** The integrations NexusAI sets up by itself, and which are added here. */
export function useBuiltIns() {
  const ready = useHomeReady();
  return useQuery({ queryKey: ["built-ins"], queryFn: () => query("integrations.builtIns", {}), enabled: ready });
}

/** One click: NexusAI starts the server in the background; its card says when it's running. */
export function useAddBuiltIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string): Promise<BuiltIns> => command("integrations.addBuiltIn", { id }),
    onSuccess: (built) => {
      client.setQueryData(["built-ins"], built);
      void client.invalidateQueries({ queryKey: ["connectors"] });
    },
  });
}

/** Whether GitHub can work here: gh there, and signed in to the server it will use. Asked of gh
 *  each time; while a sign-in waits, asked again every few seconds until it ends. */
export function useGitHubAccount(enabled = true) {
  const ready = useHomeReady();
  return useQuery({
    queryKey: ["github-account"],
    queryFn: () => query("integrations.githubAccount", {}),
    enabled: ready && enabled,
    refetchInterval: (state) => (state.state.data?.sign_in?.state === "waiting" ? 3000 : false),
  });
}

function useGitHubCommand(run: () => Promise<GitHubAccount>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: (account) => client.setQueryData(["github-account"], account) });
}

export const useStartGitHubSignIn = () => useGitHubCommand(() => command("integrations.githubSignIn.start", {}));
export const useCancelGitHubSignIn = () => useGitHubCommand(() => command("integrations.githubSignIn.cancel", {}));
