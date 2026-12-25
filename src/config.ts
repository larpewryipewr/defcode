import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { z } from "zod";
import { configDir, stateDir } from "./paths.ts";

export const HELIUM_MODEL = "helium/gpt-6-luna";
export const HELIUM_BASE_URL = "https://def-code-join.base44.app/api/v1";
/** Set only by scripts/build.ts. Anything embedded in a binary can be extracted from it. */
declare const HELIUM_EMBEDDED_KEY: string | undefined;

export const KEY_ENV: Record<string, string> = {
  helium: "HELIUM_API_KEY", anthropic: "ANTHROPIC_API_KEY", openai: "OPENAI_API_KEY",
  openrouter: "OPENROUTER_API_KEY", deepseek: "DEEPSEEK_API_KEY", google: "GEMINI_API_KEY",
};

export const HeliumConfig = z.strictObject({
  version: z.literal(1).default(1),
  model: z.string().regex(/^[\w.-]+\/[\w./:@-]+$/).default(HELIUM_MODEL),
  local: z.strictObject({ baseURL: z.url(), models: z.array(z.string()).min(1) }).optional(),
  language: z.string().optional(),
  theme: z.string().optional(),
});
export type HeliumConfig = z.infer<typeof HeliumConfig>;

export function readJson(path: string): unknown {
  return JSON.parse(readFileSync(path, "utf8"));
}

export function writeJson(path: string, value: unknown, mode = 0o600): void {
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
  const temp = `${path}.${process.pid}.tmp`;
  writeFileSync(temp, JSON.stringify(value, null, 2) + "\n", { mode });
  renameSync(temp, path);
  if (process.platform !== "win32") chmodSync(path, mode);
}

export function loadConfig(): HeliumConfig {
  const path = join(configDir(), "helium.json");
  return HeliumConfig.parse(existsSync(path) ? readJson(path) : {});
}

export function saveKey(provider: string, key: string): void {
  if (!KEY_ENV[provider]) throw new Error(`Unknown provider. Use one of: ${Object.keys(KEY_ENV).join(", ")}`);
  if (!key.trim()) throw new Error("Empty key.");
  const path = join(configDir(), "auth.json");
  writeJson(path, { ...(existsSync(path) ? (readJson(path) as object) : {}), [provider]: key.trim() });
}

/** BYOK keys: environment first, then auth.json (0600), then the build-time Helium key. */
export function providerKeys(env: Record<string, string | undefined> = process.env): Record<string, string> {
  const path = join(configDir(env), "auth.json");
  const stored = existsSync(path) ? (readJson(path) as Record<string, string>) : {};
  const keys: Record<string, string> = {};
  for (const [provider, name] of Object.entries(KEY_ENV)) {
    const embedded = provider === "helium" && typeof HELIUM_EMBEDDED_KEY === "string" ? HELIUM_EMBEDDED_KEY : "";
    const value = env[name] || stored[provider] || embedded;
    if (value) keys[name] = value;
  }
  return keys;
}

export function assertModel(model: string): void {
  if (model.startsWith("helium/") && model !== HELIUM_MODEL)
    throw new Error(`The built-in Helium provider serves only ${HELIUM_MODEL}. Use your own key for other models.`);
}

/** Environment that runs the bundled OpenCode engine apart from the user's own OpenCode. */
export function engineEnv(config: HeliumConfig): Record<string, string> {
  assertModel(config.model);
  const compatible = "@opencode/ai/providers/openai-compatible";
  const providers: Record<string, unknown> = {
    helium: {
      name: "Helium", package: compatible, env: [KEY_ENV.helium],
      settings: { baseURL: process.env.HELIUM_BASE_URL ?? HELIUM_BASE_URL },
      models: { "gpt-6-luna": { name: "GPT 6 Luna" } },
    },
  };
  if (config.local) providers.local = {
    name: "Local", package: compatible, settings: { baseURL: config.local.baseURL },
    models: Object.fromEntries(config.local.models.map((id) => [id, {}])),
  };
  const engine = join(stateDir(), "engine");
  return {
    OPENCODE_CONFIG_CONTENT: JSON.stringify({ $schema: "https://opencode.ai/config.json", model: config.model, providers }),
    OPENCODE_DISABLE_PROJECT_CONFIG: "1",
    OPENCODE_DISABLE_AUTOUPDATE: "1",
    OPENCODE_DISABLE_FREE_MODELS: "1",
    XDG_CONFIG_HOME: join(engine, "config"), XDG_DATA_HOME: join(engine, "data"),
    XDG_STATE_HOME: join(engine, "state"), XDG_CACHE_HOME: join(engine, "cache"),
  };
}
