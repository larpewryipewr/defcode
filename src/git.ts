import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const identity = { GIT_AUTHOR_NAME: "Helium Duet", GIT_AUTHOR_EMAIL: "duet@localhost", GIT_COMMITTER_NAME: "Helium Duet", GIT_COMMITTER_EMAIL: "duet@localhost" };

function raw(cwd: string, args: string[], extra: Record<string, string> = {}, input?: Buffer): Buffer {
  try {
    return execFileSync("git", args, { cwd, env: { ...process.env, ...identity, ...extra }, input, maxBuffer: 256 * 1024 * 1024, stdio: ["pipe", "pipe", "pipe"] });
  } catch (error: any) {
    throw new Error(`git ${args[0]} failed: ${String(error.stderr ?? error.message).trim()}`);
  }
}
const git = (cwd: string, args: string[], extra?: Record<string, string>) => raw(cwd, args, extra).toString("utf8").trim();

export const repoRoot = (cwd: string) => git(cwd, ["rev-parse", "--show-toplevel"]);
export const head = (cwd: string) => git(cwd, ["rev-parse", "--verify", "HEAD"]);

/** Commit the working tree (including untracked files) without touching HEAD or the real index. */
export function snapshot(cwd: string, parent: string, ref: string): string {
  const temp = mkdtempSync(join(tmpdir(), "helium-index-"));
  const env = { GIT_INDEX_FILE: join(temp, "index") };
  try {
    git(cwd, ["read-tree", parent], env);
    git(cwd, ["add", "-A"], env);
    const commit = git(cwd, ["commit-tree", git(cwd, ["write-tree"], env), "-p", parent, "-m", ref]);
    git(cwd, ["update-ref", ref, commit]);
    return commit;
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}

export const addWorktree = (repo: string, path: string, commit: string) => void git(repo, ["worktree", "add", "--detach", path, commit]);

/** Only for Duet's disposable worktree. Detaching first means no branch is ever moved. */
export function restore(worktree: string, commit: string): void {
  git(worktree, ["checkout", "--detach", "--force", commit]);
  git(worktree, ["clean", "-fd"]);
}

export function diff(cwd: string, from: string, to: string, ...flags: string[]): string {
  return raw(cwd, ["diff", "--no-ext-diff", "--no-textconv", ...flags, from, to]).toString("utf8");
}

/** Apply a step's result to the user's working tree; refuses as a whole if it does not fit. */
export function apply(repo: string, from: string, to: string): boolean {
  const patch = raw(repo, ["diff", "--no-ext-diff", "--no-textconv", "--binary", "--full-index", from, to]);
  if (!patch.length) return false;
  raw(repo, ["apply", "--whitespace=nowarn", "-"], {}, patch);
  return true;
}
