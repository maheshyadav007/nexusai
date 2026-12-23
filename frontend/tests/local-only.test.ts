import { readFileSync } from "node:fs";
import { expect, it } from "vitest";

// There's no login, so a server that listens on the network gives everyone on it the mail (PV-5).
it("the app is served to this computer only", () => {
  const { scripts } = JSON.parse(readFileSync("package.json", "utf8")) as { scripts: { dev: string; start: string } };
  const served = [scripts.dev, scripts.start, ...readFileSync("../Makefile", "utf8").split("\n")].filter((line) => /next (dev|start)/.test(line));
  expect(served).toHaveLength(3);
  for (const line of served) expect(line).toContain("-H 127.0.0.1");
});
