"use client";

import * as RadixToast from "@radix-ui/react-toast";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { t } from "@/ui/strings";
import { IconButton } from "./IconButton";

export interface ToastMessage {
  title: string;
  description?: string;
  tone?: "neutral" | "danger";
  action?: { label: string; run: () => void };
}

let lastId = 0;

const ToastContext = createContext<(message: ToastMessage) => void>(() => {});

export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<(ToastMessage & { id: string })[]>([]);
  const show = useCallback((message: ToastMessage) => setToasts((current) => [...current, { ...message, id: String(++lastId) }]), []);
  const value = useMemo(() => show, [show]);
  return (
    <ToastContext.Provider value={value}>
      <RadixToast.Provider label={t("common.notification")}>
        {children}
        {toasts.map((toast) => (
          <RadixToast.Root key={toast.id} onOpenChange={(open) => (open ? null : setToasts((current) => current.filter((item) => item.id !== toast.id)))} className="flex animate-rise data-[state=closed]:animate-sink-out items-center justify-between gap-3 rounded-md border border-line-subtle bg-surface-raised p-3 text-ink-primary shadow-overlay">
            <div>
              <RadixToast.Title className={`text-md font-medium ${toast.tone === "danger" ? "text-status-danger" : ""}`}>{toast.title}</RadixToast.Title>
              {toast.description ? <RadixToast.Description className="mt-1 text-sm text-ink-muted">{toast.description}</RadixToast.Description> : null}
            </div>
            {toast.action ? <RadixToast.Action altText={toast.action.label} onClick={toast.action.run} className="focus-ring ml-auto text-md text-ink-primary">{toast.action.label}</RadixToast.Action> : null}
            <RadixToast.Close asChild>
              <IconButton icon="close" label={t("common.close")} tooltip={false} />
            </RadixToast.Close>
          </RadixToast.Root>
        ))}
        {/* Top right, under the top bar, so a notice never covers a page's bottom bar or the Ask
            button (2026-11-29). */}
        <RadixToast.Viewport className="fixed right-0 top-topbar z-float mt-header flex w-popover max-w-full flex-col gap-2 p-4 outline-none" />
      </RadixToast.Provider>
    </ToastContext.Provider>
  );
}
