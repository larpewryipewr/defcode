import { afterAll, beforeAll, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { scopedEnv } from "../src/adapters.ts";
import { engineEnv, loadConfig } from "../src/config.ts";
import * as duet from "../src/duet.ts";
import { startProxy } from "../src/proxy.ts";
import { convert } from "../src/migrate.ts";
import { exec } from "../src/process.ts";
import { Pipeline, Step } from "../src/schema.ts";

const root = mkdtempSync(join(tmpdir(), "helium-test-"));
const repo = join(root, "repo");
const git = (...args: string[]) => execFileSync("git", args, { cwd: repo }).toString();
const file = (name: string) => readFileSync(join(repo, name), "utf8");

beforeAll(() => {
  process.env.HELIUM_HOME = join(root, "home");
  execFileSync("git", ["init", "-q", repo]);
  git("config", "user.email", "t@t"); git("config", "user.name", "t");
  writeFileSync(join(repo, "a.txt"), "committed\n");
  git("add", "-A"); git("commit", "-qm", "init");
  writeFileSync(join(repo, "a.txt"), "uncommitted\n"); // must survive untouched
});
afterAll(() => rmSync(root, { recursive: true, force: true }));

const agent = (id: string, code: string, extra = {}) => ({ id, role: id, adapter: "custom", command: ["sh", "-c", code], ...extra });

test("isolation, read-only revert, handoff, rollback and apply", async () => {
  const run = await duet.start(repo, {
    version: 1, name: "t", steps: [
      agent("one", "cat > /dev/null; echo one > one.txt; echo '## Handoff'; echo made-one"),
      agent("two", "grep -q made-one && echo saw-handoff; echo two > two.txt"),
      agent("peek", "echo x > peek.txt; echo looked", { access: "read" }),
    ],
  }, "task");
  expect(run.steps.map((s) => s.ok)).toEqual([true, true, true]);
  expect(run.steps[1]!.summary).toContain("saw-handoff");
  expect(existsSync(join(repo, "one.txt"))).toBe(false);
  expect(git("status", "--porcelain").trim()).toBe("M a.txt");

  duet.rollback(run.id, 1);
  expect(duet.applyRun(run.id)).toBe(true);
  expect(file("one.txt")).toBe("one\n");
  expect(existsSync(join(repo, "two.txt"))).toBe(false);
  expect(file("a.txt")).toBe("uncommitted\n");
});

test("a failing step stops the pipeline", async () => {
  const run = await duet.start(repo, { version: 1, name: "f", steps: [agent("bad", "exit 3"), agent("never", "echo hi")] }, "task");
  expect(run.steps).toHaveLength(1);
  expect(run.steps[0]!.error).toContain("exit code 3");
});

test("timeouts kill the whole process tree", async () => {
  const marker = join(root, "survived");
  const result = await exec({ command: "sh", args: ["-c", `(sleep 2; touch ${marker}) & sleep 30`], cwd: root, env: process.env as Record<string, string>, timeoutMs: 300, idleMs: 10_000 });
  expect(result.reason).toBe("timeout");
  await Bun.sleep(2300);
  expect(existsSync(marker)).toBe(false);
});

test("at most five steps", () => {
  const steps = Array.from({ length: 6 }, (_, i) => agent(`s${i}`, "true"));
  expect(Pipeline.safeParse({ version: 1, name: "x", steps }).success).toBe(false);
});

test("keys are scoped to the CLI that owns them", () => {
  Object.assign(process.env, { ANTHROPIC_API_KEY: "a", OPENAI_API_KEY: "o", HELIUM_API_KEY: "h", GITHUB_TOKEN: "g" });
  const env = (adapter: string) => scopedEnv(Step.parse({ id: "x", role: "x", adapter }));
  expect(env("claude")).toMatchObject({ ANTHROPIC_API_KEY: "a" });
  for (const name of ["OPENAI_API_KEY", "HELIUM_API_KEY", "GITHUB_TOKEN"]) expect(env("claude")[name]).toBeUndefined();
  expect(env("codex")).toMatchObject({ OPENAI_API_KEY: "o" });
  expect(env("codex").GITHUB_TOKEN).toBeUndefined();
  for (const k of ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "HELIUM_API_KEY", "GITHUB_TOKEN"]) delete process.env[k];
});

test("migration and the single built-in model", () => {
  expect(convert({ provider: "defcode-free", model: "auto" }).config.model).toBe("helium/gpt-6-luna");
  expect(convert({ provider: "ollama", model: "qwen3", base_url: "http://127.0.0.1:11434" }).config.local?.baseURL).toBe("http://127.0.0.1:11434/v1");
  expect(() => engineEnv({ ...loadConfig(), model: "helium/other" })).toThrow();
});

test("the proxy removes stream_options and streams the full reply back", async () => {
  let seen: any;
  const backend = Bun.serve({ port: 0, async fetch(r) { seen = await r.json(); return Response.json({ choices: [{ message: { content: "hi" }, finish_reason: "stop" }] }); } });
  const proxy = startProxy(`http://127.0.0.1:${backend.port}`);
  const reply = await fetch(`${proxy.url}/chat/completions`, { method: "POST", body: JSON.stringify({ model: "gpt-6-luna", stream: true, stream_options: { include_usage: true } }) });
  const text = await reply.text();
  proxy.stop(); backend.stop(true);
  expect(seen).toEqual({ model: "gpt-6-luna", max_tokens: 8192 });
  expect(text).toContain('"content":"hi"');
  expect(text.trim().endsWith("[DONE]")).toBe(true);
});
