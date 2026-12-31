import { chmodSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { writeEngineFiles } from "./themes.ts";
import { z } from "zod";
import { configDir, stateDir } from "./paths.ts";

import { enginePlugins } from "./plugins.ts";
import { DEFAULT_EMAIL } from "./credit.ts";

export const VERSION = "1.2 (Based on OpenCode 2.7.0)";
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
  small: z.string().optional(),
  language: z.enum(["ru", "en", "de", "es", "fr", "zh"]).default("ru"),
  theme: z.enum(["dark", "light", "system"]).default("dark"),
  accent: z.enum(["teal", "blue", "violet"]).default("teal"),
  fontSize: z.number().int().min(12).max(22).default(15),
  density: z.enum(["compact", "normal"]).default("normal"),
  filePanel: z.boolean().default(true),
  mono: z.boolean().default(false),
  coAuthor: z.boolean().default(true),
  coEmail: z.string().regex(/^[\w.+-]+@[a-z0-9.-]+\.[a-z]{2,}$/i).default(DEFAULT_EMAIL),
  askEdit: z.boolean().default(true),
  askShell: z.boolean().default(true),
  hideIgnored: z.boolean().default(true),
  external: z.boolean().default(false),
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

type Vault = Record<string,string>;
function vault(env = process.env): Vault {
  const path = join(configDir(env), "auth.json");
  return existsSync(path) ? readJson(path) as Vault : {};
}
function slotId(provider:string, slot:number) {
  if (!Number.isInteger(slot) || slot < 1 || slot > 5 || (slot !== 1 && !["openai","anthropic"].includes(provider)))
    throw new Error("OpenAI / Anthropic: 1–5");
  return slot === 1 ? provider : provider + ":" + slot;
}
export function keySlots() {
  const data = vault();
  return Object.fromEntries(["openai","anthropic"].map(p => [p,{
    active: Number(data[p+":active"] || 1),
    filled: [1,2,3,4,5].filter(n => data[slotId(p,n)] || (n===1 && process.env[KEY_ENV[p]])),
    env: !!process.env[KEY_ENV[p]]
  }]));
}
export function selectKey(provider:string, slot:number, remove=false) {
  if (!["openai","anthropic"].includes(provider)) throw new Error("Choose openai or anthropic");
  const data=vault(), id=slotId(provider,slot);
  if (remove) {
    delete data[id];
    if (Number(data[provider+":active"])===slot) delete data[provider+":active"];
  } else {
    if (slot!==1 && !data[id]) throw new Error("Пустой слот. Введите ключ.");
    data[provider+":active"]=String(slot);
  }
  writeJson(join(configDir(),"auth.json"),data);
}
export function saveKey(provider: string, key: string, slot=1): void {
  if (!Object.hasOwn(KEY_ENV,provider)) throw new Error(`Unknown provider. Use one of: ${Object.keys(KEY_ENV).join(", ")}`);
  if (!key.trim()) throw new Error("Empty key.");
  const path = join(configDir(), "auth.json");
  const data=vault();
  data[slotId(provider,slot)]=key.trim();
  if (["openai","anthropic"].includes(provider)) data[provider+":active"]=String(slot);
  writeJson(path,data);
}

/** BYOK keys: environment first, then auth.json (0600), then the build-time Helium key. */
export function providerKeys(env: Record<string, string | undefined> = process.env): Record<string, string> {
  const path = join(configDir(env), "auth.json");
  const stored = existsSync(path) ? (readJson(path) as Record<string, string>) : {};
  const keys: Record<string, string> = {};
  for (const [provider, name] of Object.entries(KEY_ENV)) {
    const embedded = provider === "helium" && typeof HELIUM_EMBEDDED_KEY === "string" ? HELIUM_EMBEDDED_KEY : "";
    const slot=Number(stored[provider+":active"] || 1);
    const value = slot===1 ? env[name] || stored[provider] || embedded : stored[slotId(provider,slot)];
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
      settings: { baseURL: process.env.HELIUM_PROXY_URL ?? HELIUM_BASE_URL },
      models: { "gpt-6-luna": { name: "GPT 6 Luna" } },
    },
  };
  if (config.local) providers.local = {
    name: "Local", package: compatible, settings: { baseURL: config.local.baseURL },
    models: Object.fromEntries(config.local.models.map((id) => [id, {}])),
  };
  // Define the chosen BYOK models so that ids newer than the engine's catalogue still work.
  for (const id of [config.model, config.small]) {
    const [provider, ...rest] = id?.split("/") ?? [];
    if (!provider || provider === "helium" || provider === "local") continue;
    const entry = (providers[provider] ??= { models: {} }) as { models: Record<string, object> };
    entry.models[rest.join("/")] = {};
  }
  const rule = (action: string, effect: string) => ({ action, resource: "*", effect });
  const permissions = [
    rule("edit", config.askEdit ? "ask" : "allow"), rule("shell", config.askShell ? "ask" : "allow"),
    rule("external_directory", config.external ? "ask" : "deny"),
  ];
  const agents = config.small && !config.model.startsWith("helium/") ? { title: { model: config.small } } : undefined;
  const engine = join(stateDir(), "engine");
  writeEngineFiles(join(engine, "config", "opencode"), config);
  return {
    OPENCODE_CONFIG_CONTENT: JSON.stringify({ $schema: "https://opencode.ai/config.json", model: config.model, providers, permissions, agents, ...enginePlugins() }),
    OPENCODE_DISABLE_PROJECT_CONFIG: "1",
    OPENCODE_DISABLE_AUTOUPDATE: "1",
    OPENCODE_DISABLE_FREE_MODELS: "1",
    XDG_CONFIG_HOME: join(engine, "config"), XDG_DATA_HOME: join(engine, "data"),
    XDG_STATE_HOME: join(engine, "state"), XDG_CACHE_HOME: join(engine, "cache"),
  };
}
