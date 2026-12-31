#!/usr/bin/env bun
import { dirname, join } from "node:path";
import { existsSync } from "node:fs";
import { spawn } from "cross-spawn";
import { z } from "zod";
import { engineBinary, scopedEnv } from "./adapters.ts";
import { engineEnv, loadConfig, readJson, saveKey, selectKey, keySlots, VERSION } from "./config.ts";
import * as duet from "./duet.ts";
import { gui } from "./gui/server.ts";
import { update } from "./update.ts";
import { migrate } from "./migrate.ts";
import { startProxy } from "./proxy.ts";
import { Pipeline, type Step } from "./schema.ts";

import { commit, credit } from "./credit.ts";
import { phoneLink } from "./link.ts";
import { changePlugin, importPlugin, plugins } from "./plugins.ts";
import { Quota } from "./quota.ts";

const USAGE = `helium ${VERSION}
helium                                   OpenCode GUI
helium cli                               terminal chat
helium update [--check]                  latest stable release from larpewryipewr/defcode
helium gui [project]                     OpenCode GUI (--web for Helium settings, --native for legacy Rust)
helium auth set <provider> [slot]        read a key from stdin
helium auth list                         show occupied slots only
helium auth use|remove openai|anthropic <1-5>
helium usage                             PC + phone quota
helium link [IPv4]                       share Helium with your phone while running
helium credit                            print co-author trailer
helium commit -m "message"               commit staged files with Helium credit
helium plugins list
helium plugins import opencode|codex|claude <path>
helium plugins enable|disable|remove <id>
helium migrate [--dry-run] [--force]     import 0.3.x settings
helium duet run <pipeline.json> <task> [--json]
helium duet resume <run> <from-step> [--json]
helium duet rollback <run> <step>        0 = before the pipeline
helium duet apply <run> [step]           copy the result into your repository
helium duet list | schema`;

async function main(argv: string[]): Promise<number> {
  const flags = new Set(argv.filter((a) => a.startsWith("--")));
  const [command, sub, ...rest] = argv.filter((a) => !a.startsWith("--"));
  if (flags.has("--help")) return console.log(USAGE), 0;
  if (flags.has("--version")) return console.log(`helium ${VERSION}`), 0;
  if (command === "update") return update(flags.has("--check"));
  if (!command || command === "gui") {
    const project = sub ?? process.cwd();
    const exe = join(dirname(process.execPath), process.platform === "win32" ? "helium-native.exe" : "helium-native");
    if (flags.has("--bridge")) return gui(project, false, true);
    if (flags.has("--native") && existsSync(exe))
      return await Bun.spawn([exe,project], {stdio:["inherit","inherit","inherit"]}).exited;
    return gui(project,!flags.has("--no-open"),false,!flags.has("--web"));
  }

  if (command === "credit") return console.log(credit(loadConfig().coEmail)), 0;
  if (command === "commit" && sub === "-m") {
    console.log(commit(rest.join(" "), loadConfig().coEmail));
    return 0;
  }
  if (command === "plugins") {
    if (sub === "import") console.log(importPlugin(rest[0]!, rest[1]!));
    else if (sub && sub !== "list") changePlugin(rest[0]!, sub);
    console.log(JSON.stringify(plugins(), null, 2));
    return 0;
  }
  if (command === "usage" || command === "link") {
    const quota = new Quota();
    const link = phoneLink(quota);
    try {
      if (command === "usage") console.log(JSON.stringify(quota.status(), null, 2));
      else {
        const code = link.start(sub);
        console.log("Secret phone code. Keep private. Ctrl+C to stop.\n" + code);
        await new Promise<void>(resolve => { process.once("SIGINT", resolve); process.once("SIGTERM", resolve); });
      }
    } finally { link.stop(); quota.close(); }
    return 0;
  }
  if (command === "cli") {
    process.env.HELIUM_PROXY_URL = startProxy().url;
    const env = scopedEnv({ adapter: "helium", passEnv: [] } as unknown as Step, engineEnv(loadConfig()));
    if (!env.HELIUM_API_KEY && loadConfig().model.startsWith("helium/")) throw new Error("No Helium key. Run: helium auth set helium");
    const child = spawn(engineBinary(), ["--standalone"], { stdio: "inherit", env });
    return new Promise((done, fail) => child.on("error", fail).on("exit", (code) => done(code ?? 1)));
  }
  if (command === "auth" && sub === "list") return console.log(keySlots()), 0;
  if (command === "auth" && (sub==="use" || sub==="remove")) {
    selectKey(rest[0]!,Number(rest[1]),sub==="remove");
    return 0;
  }
  if (command === "auth" && sub === "set" && rest[0]) {
    if (process.stdin.isTTY) console.error("Paste the key, then press Enter and Ctrl-D:");
    saveKey(rest[0], await Bun.stdin.text(), Number(rest[1] ?? 1));
    return console.log("Saved."), 0;
  }
  if (command === "migrate") {
    console.log(JSON.stringify(migrate({ dryRun: flags.has("--dry-run"), force: flags.has("--force") }), null, 2));
    return 0;
  }
  if (command !== "duet") return console.error(USAGE), 2;
  if (sub === "list") return console.log(duet.list().join("\n")), 0;
  if (sub === "schema") return console.log(JSON.stringify(z.toJSONSchema(Pipeline, { io: "input" }), null, 2)), 0;
  if (sub === "rollback" && rest.length === 2) return duet.rollback(rest[0]!, Number(rest[1])), 0;
  if (sub === "apply" && rest[0]) {
    console.log(duet.applyRun(rest[0], rest[1] ? Number(rest[1]) : undefined) ? "Applied." : "Nothing to apply.");
    return 0;
  }

  const controller = new AbortController();
  for (const signal of ["SIGINT", "SIGTERM"] as const) process.once(signal, () => controller.abort());
  const options: duet.Options = {
    signal: controller.signal,
    onEvent: (e) => {
      if (flags.has("--json")) return console.log(JSON.stringify(e));
      if (e.type === "run") console.log(`Run ${e.runId}`);
      if (e.type === "step-start") console.log(`\n[${e.index + 1}] ${e.step} (${e.adapter})`);
      if (e.type === "log") console.log(`  ${e.text.replaceAll("\n", "\n  ")}`);
      if (e.type === "step-end") console.log(`[${e.index + 1}] ${e.ok ? "ok" : "FAILED: " + e.error} · ${(e.ms / 1000).toFixed(1)}s`);
    },
  };
  let run: duet.Run;
  if (sub === "run" && rest.length >= 2) run = await duet.start(process.cwd(), readJson(rest[0]!), rest.slice(1).join(" "), options);
  else if (sub === "resume" && rest.length === 2) run = await duet.resume(rest[0]!, Number(rest[1]), options);
  else return console.error(USAGE), 2;
  return run.steps.length === run.pipeline.steps.length && run.steps.every((s) => s.ok) ? 0 : 1;
}

main(process.argv.slice(2)).then(
  (code) => process.exit(code),
  (error) => { console.error(error instanceof z.ZodError ? z.prettifyError(error) : error.message); process.exit(1); },
);
