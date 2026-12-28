import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

const TEST_SETTINGS = ["-f", "docker-compose.yml", "-f", "docker-compose.e2e.yml"];

function compose(...command: string[]) {
  const options = { cwd: resolve(__dirname, ".."), stdio: "pipe", encoding: "utf8" } as const;
  return execFileSync("docker", ["compose", ...command], options);
}

const startServices = (files: string[] = []) =>
  compose(...files, "up", "-d", "--wait", "--no-deps", "backend", "worker");

/** The tests have a database and a bucket of their own, both called e2e. */
function removeDatabase() {
  compose("exec", "-T", "postgres", "sh", "-c", 'dropdb --if-exists --force -U "$POSTGRES_USER" e2e');
}

function createDatabase() {
  removeDatabase(); // left over if the last run was interrupted
  compose("exec", "-T", "postgres", "sh", "-c", 'createdb -U "$POSTGRES_USER" e2e');
  const migrate = ["run", "--rm", "-T", "--no-deps", "backend-tools", "alembic", "upgrade", "head"];
  compose(...TEST_SETTINGS, "--profile", "tools", ...migrate);
}

function removeBucket() {
  const weed = (command: string) =>
    compose("exec", "-T", "storage", "sh", "-c", `echo '${command}' | weed shell`);
  weed("s3.bucket.delete -name e2e");
  // weed reports success even when a command fails.
  if (/^\s*e2e\s/m.test(weed("s3.bucket.list"))) throw new Error("The e2e bucket was not deleted");
}

/** Uses docker-compose.e2e.yml during the tests, and restores the normal settings afterwards. */
export default function useTestSettings() {
  createDatabase();
  startServices(TEST_SETTINGS);
  return () => {
    startServices();
    removeDatabase();
    removeBucket();
  };
}
