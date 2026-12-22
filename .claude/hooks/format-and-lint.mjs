#!/usr/bin/env node
// PostToolUse hook for Edit|Write: auto-format, then lint, the file Claude just changed.
// Formatting is silent. Lint errors exit with code 2 so Claude sees and fixes them.
// Tools that are not installed yet are skipped. Cross-platform (Windows, WSL, macOS, Linux).

import { readFileSync, existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";

let payload;
try {
  payload = JSON.parse(readFileSync(0, "utf8"));
} catch {
  process.exit(0);
}

const filePath = payload?.tool_input?.file_path;
if (!filePath) process.exit(0);

const projectDir = path.resolve(payload.cwd ?? process.cwd());
const absolute = path.resolve(projectDir, filePath);
if (!existsSync(absolute)) process.exit(0);

const run = (command, args, cwd) =>
  spawnSync(command, args, { cwd, encoding: "utf8", timeout: 45000 });

const ext = path.extname(absolute);
const inDir = (dir) => path.relative(path.join(projectDir, dir), absolute).startsWith("..") === false;

if (ext === ".py" && inDir("backend")) {
  const format = run("ruff", ["format", absolute], projectDir);
  if (format.error?.code === "ENOENT") process.exit(0); // ruff not installed: skip
  const lint = run("ruff", ["check", absolute], projectDir);
  if (lint.status !== 0) {
    console.error(`${lint.stdout ?? ""}${lint.stderr ?? ""}`);
    process.exit(2);
  }
} else if ([".ts", ".tsx", ".js", ".jsx", ".json", ".css"].includes(ext) && inDir("frontend")) {
  const frontendDir = path.join(projectDir, "frontend");
  if (existsSync(path.join(frontendDir, "node_modules"))) {
    // shell:true lets Windows resolve npx.cmd; the path is quoted for spaces.
    spawnSync(`npx --no-install prettier --write "${absolute}"`, {
      cwd: frontendDir,
      shell: true,
      timeout: 45000,
    });
  }
}

process.exit(0);
