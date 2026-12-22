#!/usr/bin/env node
// PreToolUse hook for Edit|Write. Exit code 2 blocks the tool call and shows stderr to Claude.
// Blocked:
//   1. Real env files (.env, .env.local, ...). `.env.example` is allowed.
//   2. Alembic migrations that already exist on origin/main (merged history is immutable).
// Written in Node (not Python/bash) so it behaves the same on Windows, WSL, macOS and Linux.

import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import path from "node:path";

function block(message) {
  console.error(`BLOCKED: ${message}`);
  process.exit(2);
}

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
const name = path.basename(absolute);

if (name.startsWith(".env") && name !== ".env.example") {
  block(`${name} holds real secrets. Edit .env.example (names only) instead.`);
}

const relative = path.relative(projectDir, absolute).split(path.sep).join("/");
if (relative.startsWith("..")) process.exit(0);

if (relative.startsWith("backend/migrations/versions/")) {
  // If git or origin/main is unavailable the command fails and we do not block.
  const result = spawnSync("git", ["cat-file", "-e", `origin/main:${relative}`], {
    cwd: projectDir,
    timeout: 10000,
  });
  if (result.status === 0) {
    block(
      `${relative} is already merged to main. Never edit applied migrations; ` +
        "create a new migration with /write-migration.",
    );
  }
}

process.exit(0);
