import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// "@/" as the app resolves it, so a test can import a feature's helpers as the app does.
export default defineConfig({ resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } }, test: { include: ["tests/**/*.test.ts"] } });
