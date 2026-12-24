#!/usr/bin/env node
/**
 * `npm run check`: the generated wire mirrors, both typechecks and the unit tests. Read-only.
 *
 * Every step runs even after one fails, so one run shows the whole list.
 */

import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import process from "node:process";

const repoRoot = dirname(dirname(fileURLToPath(import.meta.url)));

// `tsc` is run through Node against the package's own entry point rather than
// through `npx`. On Windows `npx` is `npx.cmd`, and since Node closed
// CVE-2024-27980 `spawnSync` refuses to launch a `.cmd` without a shell — it
// fails `EINVAL` with `status: null`, which this script then reported as a
// failing typecheck. The check looked like it was running for as long as it
// happened to agree with reality.
const tsc = join(repoRoot, "node_modules", "typescript", "bin", "tsc");
// Same reasoning as `tsc` above — the package's own entry point, never `npx`.
const vitest = join(repoRoot, "node_modules", "vitest", "vitest.mjs");

const checks = [
  ["protocol", process.execPath, [join(repoRoot, "scripts", "gen-protocol.mjs"), "--check"]],
  ["typecheck", process.execPath, [tsc, "--noEmit"]],
  ["electron typecheck", process.execPath, [tsc, "-p", join(repoRoot, "electron", "tsconfig.json")]],
  ["unit", process.execPath, [vitest, "run"]],
];

const failed = [];

for (const [name, cmd, args] of checks) {
  console.log(`\n=== ${name} ===`);
  const result = spawnSync(cmd, args, { stdio: "inherit", cwd: repoRoot });
  if (result.status !== 0) failed.push(name);
}

if (failed.length > 0) {
  console.error(`\n${failed.length} of ${checks.length} failed: ${failed.join(", ")}`);
  process.exit(1);
}
console.log(`\nall ${checks.length} checks current`);
