import { homedir } from "node:os";
import { join } from "node:path";

type Env = Record<string, string | undefined>;

function root(kind: "config" | "state", env: Env): string {
  if (env.HELIUM_HOME) return join(env.HELIUM_HOME, kind);
  if (process.platform === "win32")
    return join(env.APPDATA ?? join(homedir(), "AppData", "Roaming"), "HeliumCode", "v1", kind);
  if (process.platform === "darwin") return join(homedir(), "Library", "Application Support", "HeliumCode", "v1", kind);
  const base = kind === "config" ? env.XDG_CONFIG_HOME ?? join(homedir(), ".config") : env.XDG_STATE_HOME ?? join(homedir(), ".local", "state");
  return join(base, "helium-code", "v1");
}

/** 1.0 never writes into the 0.3.x folders. */
export const configDir = (env: Env = process.env) => root("config", env);
export const stateDir = (env: Env = process.env) => root("state", env);

/** Where Helium Code 0.3.x kept its settings (read-only for the migrator). */
export function legacyConfigDir(env: Env = process.env): string {
  if (process.platform === "win32") return join(env.APPDATA ?? join(homedir(), "AppData", "Roaming"), "DefCode");
  if (process.platform === "darwin") return join(homedir(), "Library", "Application Support", "DefCode");
  return join(env.XDG_CONFIG_HOME ?? join(homedir(), ".config"), "defcode");
}
