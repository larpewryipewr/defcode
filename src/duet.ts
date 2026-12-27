import { randomUUID } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { invocation, scopedEnv } from "./adapters.ts";
import { loadConfig, readJson, writeJson } from "./config.ts";
import * as git from "./git.ts";
import { startProxy } from "./proxy.ts";
import { buildPrompt, summarize } from "./handoff.ts";
import { stateDir } from "./paths.ts";
import { exec, sanitize } from "./process.ts";
import { Pipeline, type Step } from "./schema.ts";

export interface StepResult { id: string; role: string; ok: boolean; snapshot: string; summary: string; error?: string; ms: number }
export interface Run { id: string; repo: string; task: string; pipeline: Pipeline; base: string; steps: StepResult[] }
export type DuetEvent =
  | { type: "run"; runId: string; worktree: string }
  | { type: "step-start"; index: number; step: string; adapter: string }
  | { type: "log"; index: number; stream: "stdout" | "stderr"; text: string }
  | { type: "step-end"; index: number; ok: boolean; error?: string; ms: number };
export interface Options { onEvent?: (event: DuetEvent) => void; signal?: AbortSignal }

const runDir = (id: string) => {
  if (!/^[a-z0-9-]+$/.test(id)) throw new Error("Invalid run id.");
  return join(stateDir(), "runs", id);
};
const tree = (id: string) => join(runDir(id), "tree");
const ref = (id: string, n: number) => `refs/helium/${id}/${n}`;
const save = (run: Run) => writeJson(join(runDir(run.id), "run.json"), run);
export const load = (id: string) => readJson(join(runDir(id), "run.json")) as Run;
export const list = () => (existsSync(join(stateDir(), "runs")) ? readdirSync(join(stateDir(), "runs")).sort() : []);

export async function start(cwd: string, pipelineInput: unknown, task: string, options: Options = {}): Promise<Run> {
  const pipeline = Pipeline.parse(pipelineInput);
  if (!task.trim()) throw new Error("Empty task.");
  const repo = git.repoRoot(resolve(cwd));
  const id = `${new Date().toISOString().replace(/\D/g, "").slice(0, 14)}-${randomUUID().slice(0, 6)}`;
  mkdirSync(runDir(id), { recursive: true, mode: 0o700 });
  // The base includes the user's uncommitted work.
  const base = git.snapshot(repo, git.head(repo), ref(id, 0));
  git.addWorktree(repo, tree(id), base);
  const run: Run = { id, repo, task, pipeline, base, steps: [] };
  save(run);
  return execute(run, options);
}

/** Go back to the state after step `n` (0 = before the pipeline) and forget later steps. */
export function rollback(id: string, n: number): Run {
  const run = load(id);
  if (!Number.isInteger(n) || n < 0 || n > run.steps.length) throw new Error(`Step must be between 0 and ${run.steps.length}.`);
  git.restore(tree(id), n === 0 ? run.base : run.steps[n - 1]!.snapshot);
  run.steps = run.steps.slice(0, n);
  save(run);
  return run;
}

export const resume = (id: string, from: number, options: Options = {}) => execute(rollback(id, from - 1), options);

export function applyRun(id: string, n?: number): boolean {
  const run = load(id);
  const count = n ?? run.steps.length;
  const result = run.steps[count - 1];
  if (!result) throw new Error("No such step.");
  if (!result.ok && n === undefined) throw new Error("The last step failed; name a step explicitly to apply it.");
  return git.apply(run.repo, run.base, result.snapshot);
}

async function execute(run: Run, options: Options): Promise<Run> {
  const proxy = startProxy();
  process.env.HELIUM_PROXY_URL = proxy.url;
  try {
    return await steps(run, options);
  } finally {
    proxy.stop();
    delete process.env.HELIUM_PROXY_URL;
  }
}

async function steps(run: Run, options: Options): Promise<Run> {
  const emit = options.onEvent ?? (() => {});
  const worktree = tree(run.id);
  emit({ type: "run", runId: run.id, worktree });
  const config = loadConfig();

  const setup = run.pipeline.setup;
  if (setup && run.steps.length === 0) {
    const env = scopedEnv({ adapter: "custom", passEnv: [] } as unknown as Step);
    const done = await exec({ command: setup[0]!, args: setup.slice(1), cwd: worktree, env, timeoutMs: 900_000, idleMs: 300_000, signal: options.signal });
    if (done.code !== 0) throw new Error(`setup failed (${done.reason}, exit ${done.code}): ${sanitize(done.stderr)}`);
  }

  for (let index = run.steps.length; index < run.pipeline.steps.length; index++) {
    if (options.signal?.aborted) break;
    const step = run.pipeline.steps[index]!;
    const before = run.steps.at(-1)?.snapshot ?? run.base;
    const prompt = buildPrompt(step, {
      task: run.task,
      previous: run.steps.at(-1),
      stat: git.diff(worktree, run.base, before, "--stat"),
      diff: git.diff(worktree, run.base, before),
    });
    emit({ type: "step-start", index, step: step.id, adapter: step.adapter });
    const log = join(runDir(run.id), `step-${index + 1}.log`);
    const started = Date.now();
    let answer = "";
    let failure: string | undefined;
    try {
      const call = invocation(step, prompt, config);
      const done = await exec({
        command: call.command, args: call.args, env: call.env, input: call.input, cwd: worktree,
        timeoutMs: step.timeoutSec * 1000, idleMs: step.idleTimeoutSec * 1000, signal: options.signal,
        onLine: (line, stream) => {
          appendFileSync(log, line + "\n", { mode: 0o600 });
          const parsed = stream === "stdout" ? call.parse(line) : { log: line };
          if (parsed.text !== undefined) answer = parsed.text;
          if (parsed.error) failure = parsed.error;
          if (parsed.log) emit({ type: "log", index, stream, text: sanitize(parsed.log) });
        },
      });
      if (done.reason !== "exit") failure = { timeout: `timed out after ${step.timeoutSec}s`, idle: `no output for ${step.idleTimeoutSec}s`, abort: "cancelled" }[done.reason];
      else if (done.code !== 0) failure ??= `exit code ${done.code}: ${sanitize(done.stderr).slice(-800)}`;
      else if (!answer.trim()) failure ??= "the CLI returned no answer";
    } catch (error) {
      failure = (error as Error).message;
    }

    let after = git.snapshot(worktree, before, ref(run.id, index + 1));
    if (step.access === "read" && git.diff(worktree, before, after)) {
      git.restore(worktree, before);
      after = before;
      emit({ type: "log", index, stream: "stderr", text: "Read-only step changed files; the changes were reverted." });
    }
    const ms = Date.now() - started;
    run.steps.push({ id: step.id, role: step.role, ok: !failure, snapshot: after, summary: summarize(answer) || `Step failed: ${failure}`, error: failure, ms });
    save(run);
    emit({ type: "step-end", index, ok: !failure, error: failure, ms });
    if (failure && !step.continueOnError) break;
  }
  return run;
}
