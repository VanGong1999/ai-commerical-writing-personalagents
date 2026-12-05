/** Compare generated registry in memory without touching the saved registry. */
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const here = dirname(fileURLToPath(import.meta.url));
const result = spawnSync(process.execPath,
  ["--experimental-strip-types", join(here, "sync-registry.ts"), "--check"],
  {cwd: join(here, ".."), stdio: "inherit"});
if (result.error) console.error(result.error.message);
process.exitCode = result.status ?? 1;
