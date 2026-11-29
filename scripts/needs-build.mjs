// Whether the frontend changed since its last production build, so `make start` (and
// `node scripts/dev.mjs start`) rebuild only when they must. Exits 0 when a build is needed.
//   node scripts/needs-build.mjs
import { existsSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const frontend = fileURLToPath(new URL("../frontend", import.meta.url));
// What the build is made from. node_modules counts through the lock file.
const SOURCES = ["app", "ui", "public", "package.json", "package-lock.json", "next.config.mjs", "app.config.json", "tsconfig.json", "postcss.config.mjs"];
const SKIP = new Set(["node_modules", ".next", "generated"]);

function newest(path) {
  if (!existsSync(path)) return 0;
  const stat = statSync(path);
  if (!stat.isDirectory()) return stat.mtimeMs;
  let latest = 0;
  for (const name of readdirSync(path)) {
    if (SKIP.has(name)) continue;
    latest = Math.max(latest, newest(join(path, name)));
  }
  return latest;
}

export function needsBuild() {
  const built = join(frontend, ".next", "BUILD_ID");
  if (!existsSync(built)) return true;
  const builtAt = statSync(built).mtimeMs;
  return SOURCES.some((source) => newest(join(frontend, source)) > builtAt);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) process.exit(needsBuild() ? 0 : 1);
