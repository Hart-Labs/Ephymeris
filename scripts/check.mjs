#!/usr/bin/env node
/**
 * `npm run check`: the generated wire mirrors, both typechecks and the unit tests. Read-only.
 *
 * Every step runs even after one fails, so one run shows the whole list. Each tool is run through Node from its
 * own entry point: `npx` is a `.cmd` on Windows, which `spawnSync` refuses to launch.
 */

import { spawnSync } from "node:child_process";
import { dirname } from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const repoRoot = dirname(dirname(fileURLToPath(import.meta.url)));
const checks = {
  protocol: ["scripts/gen-protocol.mjs", "--check"],
  typecheck: ["node_modules/typescript/bin/tsc", "--noEmit"],
  "electron typecheck": ["node_modules/typescript/bin/tsc", "-p", "electron/tsconfig.json"],
  unit: ["node_modules/vitest/vitest.mjs", "run"],
};

const failed = Object.entries(checks).filter(([name, args]) => {
  console.log(`\n=== ${name} ===`);
  return spawnSync(process.execPath, args, { stdio: "inherit", cwd: repoRoot }).status !== 0;
});

if (failed.length > 0) {
  console.error(`\nfailed: ${failed.map(([name]) => name).join(", ")}`);
  process.exit(1);
}
console.log("\nall checks current");
