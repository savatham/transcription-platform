import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

const TEST_INBOX = ["-f", "docker-compose.yml", "-f", "docker-compose.e2e.yml"];

function startBackend(files: string[] = []) {
  const command = ["compose", ...files, "up", "-d", "--wait", "--no-deps", "backend"];
  execFileSync("docker", command, { cwd: resolve(__dirname, ".."), stdio: "pipe" });
}

/** Sends the tests' emails to the test inbox, and puts the normal settings back afterwards. */
export default function useTestInbox() {
  startBackend(TEST_INBOX);
  return () => startBackend();
}
