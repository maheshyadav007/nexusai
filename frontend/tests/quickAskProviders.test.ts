import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { describe, expect, it } from "vitest";

// Quick ask runs with no AssistantProvider above it (app/quick/page.tsx). On 2026-12-05 a routine waiting
// for a yes crashed the box because its card asked for one. Anything quick ask can draw must use the
// IfAny form of these hooks instead.
const STRICT = /\b(useAssistant|useNewChat)\(/;
const DEFINED_IN = new Set(["ui/features/assistant/AssistantProvider.tsx", "ui/features/assistant/newChat.ts"]);

function resolve(from: string, spec: string): string | null {
  const base = spec.startsWith("@/") ? spec.slice(2) : spec.startsWith(".") ? join(dirname(from), spec) : null;
  if (!base) return null;
  for (const ext of ["", ".tsx", ".ts", "/index.tsx", "/index.ts"]) {
    const file = base + ext;
    if (existsSync(file) && statSync(file).isFile()) return file;
  }
  return null;
}

function reachable(entry: string): string[] {
  const seen = new Set<string>();
  const visit = (file: string) => {
    if (seen.has(file)) return;
    seen.add(file);
    for (const match of readFileSync(file, "utf8").matchAll(/from\s+"([^"]+)"/g)) {
      const next = resolve(file, match[1] ?? "");
      if (next?.startsWith("ui/")) visit(next);
    }
  };
  visit(entry);
  return [...seen];
}

describe("quick ask", () => {
  it("draws nothing that needs the chat panel's provider", () => {
    const offenders = reachable("ui/features/assistant/QuickAsk.tsx").filter((file) => !DEFINED_IN.has(file) && STRICT.test(readFileSync(file, "utf8")));
    expect(offenders).toEqual([]);
  });
});
