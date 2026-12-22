#!/usr/bin/env node
// PreToolUse hook for Edit|Write. Exit code 2 blocks the tool call and shows stderr to Claude.
// Blocked:
//   1. Real env files (.env, .env.local, ...). `.env.example` is allowed.
//   2. Alembic migrations that already exist on origin/main (merged history is immutable).
// Written in Node (not Python/bash) so it behaves the same on Windows, WSL, macOS and Linux.

import { existsSync, readFileSync } from "node:fs";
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

const absolute = path.resolve(payload.cwd ?? process.cwd(), filePath);
const name = path.basename(absolute);

if (name.startsWith(".env") && name !== ".env.example") {
  block(`${name} holds real secrets. Edit .env.example (names only) instead.`);
}

// Ask git where the file sits in its repository instead of trusting the session's current folder,
// which may be a subfolder or another worktree. The file's own folder may not exist yet.
let existingDir = path.dirname(absolute);
while (!existsSync(existingDir) && path.dirname(existingDir) !== existingDir) {
  existingDir = path.dirname(existingDir);
}
const prefix = spawnSync("git", ["rev-parse", "--show-prefix"], {
  cwd: existingDir,
  encoding: "utf8",
  timeout: 10000,
});
if (prefix.status !== 0) process.exit(0); // not in a git repository
const relative =
  prefix.stdout.trim() + path.relative(existingDir, absolute).split(path.sep).join("/");

if (relative.startsWith("backend/migrations/versions/")) {
  // If git or origin/main is unavailable the command fails and we do not block.
  const result = spawnSync("git", ["cat-file", "-e", `origin/main:${relative}`], {
    cwd: existingDir,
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
