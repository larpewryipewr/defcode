import { pathToFileURL } from "node:url";
import { existsSync, mkdirSync, writeFileSync, lstatSync, readFileSync, readdirSync, realpathSync } from "node:fs";
import { basename, dirname, extname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { homedir } from "node:os";
import { z } from "zod";
import { configDir, stateDir } from "./paths.ts";
import { readJson, writeJson } from "./config.ts";

const Source = z.enum(["opencode", "codex", "claude"]);
const Entry = z.object({
  id: z.string().regex(/^[a-z0-9][a-z0-9-]*$/), source: Source, path: z.string(), enabled: z.boolean()
});
type Plugin = z.infer<typeof Entry>;
const registry = () => join(configDir(), "plugins.json");
const read = () => existsSync(registry()) ? z.array(Entry).parse(readJson(registry())) : [];
const slug = (name: string) => name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
const isScript = (p: string) => /\.(js|ts)$/.test(p) && !p.endsWith(".d.ts");
function text(path: string) {
  const stat = lstatSync(path);
  if (!stat.isFile() || stat.size > 512 * 1024) throw new Error("Invalid or oversized plugin file: " + basename(path));
  return readFileSync(path, "utf8");
}

function inspect(source: Plugin["source"], path: string) {
  const dir = lstatSync(path).isDirectory();
  const root = dir ? path : dirname(path);
  const skills: string[] = [], scripts: string[] = [];
  const commands: Record<string, {template: string}> = Object.create(null);
  const skipped: string[] = [];
  function safe(name: string) {
    if (!name || isAbsolute(name) || name.includes("\0") || name.split(/[\\/]/).includes(".."))
      throw new Error("Invalid plugin path");
    const file = resolve(root, name);
    if (!existsSync(file)) return "";
    const real = realpathSync(file);
    const rel = relative(root, real);
    if (real !== file || isAbsolute(rel) || rel === ".." || rel.startsWith(".." + sep)) throw new Error("Plugin path escapes folder");
    return file;
  }
  if (!dir && (source !== "opencode" || !isScript(path))) throw new Error("Select the plugin root folder.");
  const manifest = dir && (source === "opencode" ? safe("package.json")
    : safe("." + source + "-plugin/plugin.json") || safe("plugin.json"));
  const data = manifest ? JSON.parse(text(manifest)) : {};
  const name = slug(typeof data.name === "string" ? data.name : dir ? basename(path) : basename(path, extname(path)));
  if (!name) throw new Error("Use a plugin name containing Latin letters or digits.");
  if (source === "opencode") {
    if (!dir || manifest || safe("index.ts") || safe("index.js")) scripts.push(path);
    else for (const file of readdirSync(path).sort()) {
      if (isScript(file)) scripts.push(safe(file));
      else if (safe(join(file,"package.json")) || safe(join(file,"index.ts")) || safe(join(file,"index.js"))) scripts.push(safe(file));
    }
  }
  const locations = (kind: string) => {
    const values: unknown[] = [kind, ...([] as unknown[]).concat(data[kind] ?? [])];
    return [...new Set(values.map(v => {
      if (typeof v !== "string") throw new Error("Expected relative " + kind + " paths");
      return safe(v);
    }).filter(Boolean))];
  };
  if (dir) {
    for (const p of locations("skills")) {
      if (!lstatSync(p).isDirectory()) throw new Error("Expected a skills directory");
      if (existsSync(join(p, "SKILL.md")) || readdirSync(p).length) skills.push(p);
    }
    if (!skills.length && safe("SKILL.md")) skills.push(root);
    for (const p of locations("commands")) {
      for (const file of lstatSync(p).isDirectory() ? readdirSync(p).filter(n=>n.endsWith(".md")).map(n=>safe(relative(root,join(p,n)))) : [p]) {
        if (!file.endsWith(".md")) continue;
        const template = text(file).replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/, "").trim();
        if (!template || /!\s*`|^\s*!/m.test(template)) { skipped.push(basename(file)); continue; }
        const id = slug(basename(file, ".md"));
        if (!id || commands[id]) throw new Error("Invalid or duplicate command name");
        commands[id] = { template };
      }
    }
    for (const f of ["hooks", ".mcp.json", "mcp.json", "agents", ".app.json"])
      if (safe(f)) skipped.push(f);
    for (const f of ["hooks","mcpServers","apps","agents"]) if (data[f] && !skipped.includes(f)) skipped.push(f);
  }
  if (!skills.length && !scripts.length && !Object.keys(commands).length)
    throw new Error("Нет совместимых компонентов (skills, commands, OpenCode JS/TS). " + skipped.join(", "));
  return { name, skills, commands, scripts, skipped };
}

export function plugins() {
  return read().map(p => {
    try {
      const parts = inspect(p.source, p.path);
      return { ...p, commands: Object.keys(parts.commands), skills: parts.skills.length, scripts: parts.scripts.length, skipped: parts.skipped };
    } catch (e) { return { ...p, error: (e as Error).message }; }
  });
}

export function importPlugin(from: string, input: string) {
  const source = Source.parse(from);
  if (!input?.trim()) throw new Error("Укажите путь к плагину.");
  let path = realpathSync(resolve(input.trim().replace(/^~(?=[/\\])/, homedir())));
  if (basename(path) === "plugin.json" || basename(path) === "package.json") {
    path = dirname(path);
    if ([".codex-plugin", ".claude-plugin"].includes(basename(path))) path = dirname(path);
  }
  const id = source + "-" + inspect(source, path).name;
  const list = read();
  if (list.some(p => p.id === id)) throw new Error("Already imported: " + id);
  writeJson(registry(), [...list, { id, source, path, enabled: false }]);
  return id;
}
export function changePlugin(id: string, action: string) {
  const list = read(), p = list.find(x => x.id === id);
  if (!p) throw new Error("Unknown plugin");
  if (action === "enable") { inspect(p.source, p.path); p.enabled = true; }
  else if (action === "disable") p.enabled = false;
  else if (action !== "remove") throw new Error("Unknown operation");
  writeJson(registry(), action === "remove" ? list.filter(x => x !== p) : list);
}

export function enginePlugins() {
  const plugins: string[] = [], skills: string[] = [];
  const commands: Record<string, { template: string }> = {};
  for (const p of read().filter(p => p.enabled)) {
    try {
      const parts = inspect(p.source, p.path);
      for (const [index, path] of parts.scripts.entries()) {
        // OpenCode 2.7.0 requires directories in config.plugins. Re-export a single
        // source file in place, preserving relative imports and avoiding project edits.
        if (lstatSync(path).isDirectory()) { plugins.push(path); continue; }
        const target = join(stateDir(), "plugin-entries", p.id + "-" + index);
        mkdirSync(target, { recursive: true, mode: 0o700 });
        writeFileSync(join(target, "index.ts"), "export { default } from " +
          JSON.stringify(pathToFileURL(path).href) + ";\n");
        plugins.push(target);
      }
      skills.push(...parts.skills);
      for (const [command, info] of Object.entries(parts.commands)) commands[p.id + "-" + command] = info;
    } catch { /* Missing plugins are shown in the manager and never prevent startup. */ }
  }
  return { plugins, skills, commands };
}

/** Expand explicitly selected imported commands in the GUI without invoking a shell. */
export function expandCommand(text: string) {
  const match = /^\/([a-z0-9-]+)(?:\s+([\s\S]*))?$/.exec(text);
  if (!match) return text;
  const entry = enginePlugins().commands[match[1]!];
  if (!entry) return text;
  const args = match[2] ?? "";
  return entry.template.includes("$ARGUMENTS")
    ? entry.template.replaceAll("$ARGUMENTS", () => args)
    : [entry.template, args].filter(Boolean).join("\n");
}
