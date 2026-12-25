import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { assertModel, engineEnv, KEY_ENV, providerKeys, type HeliumConfig } from "./config.ts";
import type { Step } from "./schema.ts";

export interface Parsed { log?: string; text?: string; error?: string }
export interface Invocation {
  command: string; args: string[]; input: string; env: Record<string, string>;
  /** Parses one stdout line. */
  parse(line: string): Parsed;
}

const SECRET = /(_API_KEY|_TOKEN|_SECRET|PASSWORD|_KEY)$/i;

/** Each CLI receives only its own vendor's credentials. */
export function scopedEnv(step: Step, extra: Record<string, string> = {}): Record<string, string> {
  const all: Record<string, string> = {};
  for (const [k, v] of Object.entries({ ...process.env, ...providerKeys() })) if (v !== undefined) all[k] = v;
  const allowed: Record<Step["adapter"], (name: string) => boolean> = {
    claude: (n) => /^(ANTHROPIC|CLAUDE)_/.test(n),
    codex: (n) => /^(OPENAI|CODEX)_/.test(n),
    opencode: (n) => n !== KEY_ENV.helium && Object.values(KEY_ENV).includes(n),
    helium: (n) => Object.values(KEY_ENV).includes(n),
    custom: () => false,
  };
  const env = Object.fromEntries(Object.entries(all).filter(([n]) => !SECRET.test(n) || allowed[step.adapter](n) || step.passEnv.includes(n)));
  return { ...env, ...extra };
}

function json(line: string): any {
  try { return JSON.parse(line); } catch { return undefined; }
}

export function engineBinary(): string {
  if (process.env.HELIUM_OPENCODE_BIN) return process.env.HELIUM_OPENCODE_BIN;
  // Compiled builds ship the engine next to the helium binary.
  const sibling = join(dirname(process.execPath), process.platform === "win32" ? "helium-engine.exe" : "helium-engine");
  if (existsSync(sibling)) return sibling;
  try {
    return join(dirname(createRequire(import.meta.url).resolve("@opencode/cli/package.json")), "bin", "opencode.exe");
  } catch {
    return "opencode";
  }
}

/** OpenCode 2.x `run --format json`. */
export function parseOpenCode(line: string): Parsed {
  const event = json(line);
  if (!event) return { log: line };
  if (event.type === "error") return { error: event.error?.message ?? event.error?.data?.message ?? "OpenCode error" };
  if (event.type === "text" || event.type === "reasoning") {
    const text = event.part?.text ?? event.text ?? "";
    return event.type === "text" ? { log: text, text } : { log: text };
  }
  if (event.type === "tool_use") return { log: `→ ${event.part?.tool ?? event.part?.name ?? "tool"}` };
  return {};
}

export function parseClaude(line: string): Parsed {
  const event = json(line);
  if (!event) return { log: line };
  if (event.type === "result")
    return event.is_error ? { error: String(event.result || event.errors?.join("; ") || event.subtype) } : { text: String(event.result ?? "") };
  if (event.type !== "assistant") return {};
  const log = (event.message?.content ?? [])
    .map((c: any) => (c.type === "text" ? c.text : c.type === "tool_use" ? `→ ${c.name}` : ""))
    .filter(Boolean).join("\n");
  return { log: log || undefined };
}

export function parseCodex(line: string): Parsed {
  const event = json(line);
  if (!event) return { log: line };
  if (event.type === "turn.failed") return { error: event.error?.message ?? "Codex turn failed" };
  if (event.type === "error") return { log: event.message };
  if (event.type !== "item.completed") return {};
  const item = event.item ?? {};
  if (item.type === "agent_message") return { log: item.text, text: item.text };
  if (item.type === "command_execution") return { log: `$ ${item.command}` };
  return {};
}

export function invocation(step: Step, prompt: string, config: HeliumConfig): Invocation {
  const write = step.access === "write";
  const model = step.model;
  // Prompts travel over stdin: no argv length limit and nothing for a shell to interpret.
  switch (step.adapter) {
    case "helium":
    case "opencode": {
      const native = step.adapter === "helium";
      const chosen = model ?? (native ? config.model : undefined);
      if (chosen) assertModel(chosen);
      return {
        command: native ? engineBinary() : "opencode",
        args: ["run", "--standalone", "--format", "json", ...(write ? ["--auto"] : ["--agent", "plan"]),
          ...(chosen ? ["--model", chosen] : []), ...step.extraArgs],
        input: prompt,
        env: scopedEnv(step, native ? engineEnv({ ...config, model: chosen! }) : {}),
        parse: parseOpenCode,
      };
    }
    case "claude":
      return {
        command: "claude",
        args: ["--print", "--output-format", "stream-json", "--verbose", "--permission-mode", write ? "acceptEdits" : "plan",
          ...(model ? ["--model", model] : []), ...step.extraArgs],
        input: prompt, env: scopedEnv(step), parse: parseClaude,
      };
    case "codex":
      return {
        command: "codex",
        args: ["exec", "--json", "--sandbox", write ? "workspace-write" : "read-only", "-c", 'approval_policy="never"',
          ...(model ? ["--model", model] : []), ...step.extraArgs, "-"],
        input: prompt, env: scopedEnv(step), parse: parseCodex,
      };
    case "custom": {
      const [command, ...args] = step.command!;
      const lines: string[] = [];
      return {
        command: command!, args: [...args, ...step.extraArgs], input: prompt, env: scopedEnv(step),
        parse: (line) => { lines.push(line); if (lines.length > 500) lines.shift(); return { log: line, text: lines.join("\n") }; },
      };
    }
  }
}
