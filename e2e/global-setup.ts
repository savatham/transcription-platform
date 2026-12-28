import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

const TEST_SETTINGS = ["-f", "docker-compose.yml", "-f", "docker-compose.e2e.yml"];

function compose(...command: string[]) {
  const options = { cwd: resolve(__dirname, ".."), stdio: "pipe", encoding: "utf8" } as const;
  return execFileSync("docker", ["compose", ...command], options);
}

const startBackend = (files: string[] = []) =>
  compose(...files, "up", "-d", "--wait", "--no-deps", "backend");

/** Removes only what these tests made: accounts named e2e-...@example.com, and their files. */
function removeTestData() {
  const sql = "DELETE FROM users WHERE email LIKE 'e2e-%@example.com'";
  const psql = `psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "${sql}"`;
  compose("exec", "-T", "postgres", "sh", "-c", psql);
  const weed = (command: string) =>
    compose("exec", "-T", "storage", "sh", "-c", `echo '${command}' | weed shell`);
  weed("s3.bucket.delete -name e2e");
  // weed reports success even when a command fails.
  if (/^\s*e2e\s/m.test(weed("s3.bucket.list"))) throw new Error("The e2e bucket was not deleted");
}

/** Uses docker-compose.e2e.yml during the tests, and restores the normal settings afterwards. */
export default function useTestSettings() {
  startBackend(TEST_SETTINGS);
  return () => {
    startBackend();
    removeTestData();
  };
}
