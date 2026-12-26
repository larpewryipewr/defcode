import { existsSync } from "node:fs";
import { join } from "node:path";
import { HELIUM_MODEL, HeliumConfig, KEY_ENV, readJson, writeJson } from "./config.ts";
import { configDir, legacyConfigDir } from "./paths.ts";

/** Pure conversion of a 0.3.x config.json. Keys are never copied: 0.3 kept them in the OS keyring. */
export function convert(legacy: Record<string, unknown>): { config: HeliumConfig; notes: string[] } {
  const notes: string[] = [];
  const text = (key: string) => (typeof legacy[key] === "string" ? (legacy[key] as string).trim() : "");
  const provider = text("provider");
  const name = text("model");
  const draft: Record<string, unknown> = {};

  if (["anthropic", "openai", "openrouter", "deepseek"].includes(provider) && name) {
    draft.model = `${provider}/${name}`;
    notes.push(`Set ${KEY_ENV[provider]} or run: helium auth set ${provider}`);
  } else if (["ollama", "lmstudio", "lm-studio"].includes(provider) && name) {
    const url = text("base_url").replace(/\/+$/, "") || "http://127.0.0.1:11434";
    draft.local = { baseURL: url.endsWith("/v1") ? url : `${url}/v1`, models: [name] };
    draft.model = `local/${name}`;
  } else {
    draft.model = HELIUM_MODEL;
    notes.push(`Provider "${provider || "none"}" was not carried over; using ${HELIUM_MODEL}.`);
  }
  const language = text("language").slice(0, 2).toLowerCase();
  if (["ru", "en"].includes(language)) draft.language = language;
  const parsed = HeliumConfig.safeParse(draft);
  if (parsed.success) return { config: parsed.data, notes };
  return { config: HeliumConfig.parse({}), notes: [...notes, "Old values were invalid; defaults written."] };
}

export function migrate({ dryRun = false, force = false } = {}) {
  const source = join(legacyConfigDir(), "config.json");
  const target = join(configDir(), "helium.json");
  if (!existsSync(source)) throw new Error(`No 0.3.x settings at ${source}`);
  if (existsSync(target) && !force && !dryRun) throw new Error(`${target} already exists (use --force).`);
  const result = convert(readJson(source) as Record<string, unknown>);
  if (!dryRun) writeJson(target, result.config);
  return { source, target, ...result };
}
