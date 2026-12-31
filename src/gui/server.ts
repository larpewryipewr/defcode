import { createInterface } from "node:readline";
/** Desktop GUI: serves ui/index.html on localhost and bridges it to a private engine server. */
import { OpenCode } from "@opencode/client";
import { execFileSync } from "node:child_process";
import { randomBytes, randomUUID } from "node:crypto";
import { existsSync, readdirSync, realpathSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { pathToFileURL } from "node:url";
import html from "../../ui/index.html" with { type: "text" };
import { engineBinary, scopedEnv } from "../adapters.ts";
import { engineEnv, HeliumConfig, KEY_ENV, loadConfig, providerKeys, keySlots, selectKey, saveKey, writeJson } from "../config.ts";
import * as git from "../git.ts";
import { configDir } from "../paths.ts";
import { startProxy } from "../proxy.ts";
import type { Step } from "../schema.ts";

import { phoneLink } from "../link.ts";
import { changePlugin, expandCommand, importPlugin, plugins } from "../plugins.ts";

const uiProvider = (p: string) => (p === "local" ? "ollama" : p);

export async function gui(project: string, openWindow: boolean, bridge = false, official = false): Promise<number> {
  const root = realpathSync(resolve(project));
  const token = randomBytes(24).toString("hex");
  const proxy = startProxy();
  process.env.HELIUM_PROXY_URL = proxy.url;
  const link = phoneLink(proxy.quota);

  let engine: { child: ReturnType<typeof Bun.spawn>; client: ReturnType<typeof OpenCode.make>; abort: AbortController } | undefined;
  const listeners = new Set<(event: object) => void>();
  const emit = (event: object) => listeners.forEach((send) => send(event));
  const snapshots = new Map<string, string>();

  const inGit = () => { try { git.head(root); return git.repoRoot(root) === root; } catch { return false; } };
  const snap = (id: string) => (inGit() ? git.snapshot(root, git.head(root), `refs/helium/gui/${id}`) : "");

  function projectFiles(hideIgnored: boolean): string[] {
    try {
      const args = ["ls-files", "--cached", "--others", ...(hideIgnored ? ["--exclude-standard"] : [])];
      return execFileSync("git", args, { cwd: root, stdio: ["ignore", "pipe", "ignore"], maxBuffer: 32e6 }).toString().split("\n").filter(Boolean).slice(0, 300);
    } catch {
      return readdirSync(root, { withFileTypes: true }).filter((e) => !e.name.startsWith(".")).map((e) => e.name + (e.isDirectory() ? "/" : "")).slice(0, 300);
    }
  }

  async function startEngine() {
    stopEngine();
    const password = randomBytes(24).toString("hex");
    const env = scopedEnv({ adapter: "helium", passEnv: [] } as unknown as Step, engineEnv(loadConfig()));
    const child = Bun.spawn([engineBinary(), "serve", "--hostname", "127.0.0.1", "--port", "0"], {
      cwd: root, env: { ...env, OPENCODE_PASSWORD: password, OPENCODE_SERVER_PASSWORD: password }, stdout: "pipe", stderr: "ignore",
    });
    let output = "";
    let url = "";
    const reader = child.stdout.getReader();
    const deadline = setTimeout(() => child.kill(), 30_000);
    while (!url) {
      const { value, done } = await reader.read();
      if (done) throw new Error("The engine did not start.");
      output += new TextDecoder().decode(value);
      url = output.match(/listening on (http:\/\/\S+)/)?.[1] ?? "";
    }
    clearTimeout(deadline);
    void (async () => { while (!(await reader.read()).done); })(); // keep the pipe drained
    const client = OpenCode.make({ baseUrl: url, headers: { authorization: "Basic " + btoa(`opencode:${password}`) } });
    const abort = new AbortController();
    engine = { child, client, abort };
    if (official) return { child, url: url + "/#token=" + password };
    void forward(client, abort.signal).catch((error) => { if (!abort.signal.aborted) console.error(error.message); });
  }
  function stopEngine() {
    engine?.abort.abort();
    engine?.child.kill();
    engine = undefined;
  }

  async function forward(client: ReturnType<typeof OpenCode.make>, signal: AbortSignal) {
    for await (const event of client.event.subscribe({ signal }) as AsyncIterable<any>) {
      const d = event.data ?? {};
      const id = d.sessionID;
      if (event.type === "session.text.delta") emit({ type: "delta", id, key: d.assistantMessageID + d.ordinal, text: d.delta });
      else if (event.type === "session.tool.input.started") snapshots.set("tool:" + d.id, d.name);
      else if (event.type === "session.tool.called") {
        const input = d.input ?? {};
        emit({ type: "tool", id, name: snapshots.get("tool:" + d.id) ?? "tool", detail: input.command ?? input.path ?? input.filePath ?? input.pattern ?? "", patch: input.patchText });
      } else if (event.type === "permission.asked") emit({ type: "ask", id, requestID: d.id, action: d.action, resources: d.resources });
      else if (event.type === "session.renamed") emit({ type: "title", id, title: d.title });
      else if (/^session\.execution\.(succeeded|failed|interrupted)$/.test(event.type)) {
        const before = snapshots.get(id);
        let diff = "", changed: string[] = [];
        if (before) {
          const after = snap(id + "-after");
          diff = git.diff(root, before, after).slice(0, 100_000);
          changed = git.diff(root, before, after, "--name-only").split("\n").filter(Boolean);
        }
        emit({ type: "done", id, diff, changed, files: projectFiles(loadConfig().hideIgnored), error: d.error?.message });
      }
    }
  }

  /** Only data: URIs and files that stay inside the project (unless access outside is allowed). */
  function attachments(files: { name: string; uri: string }[] = [], text: string) {
    const list = files.filter((f) => f.uri.startsWith("data:")).map((f) => ({ uri: f.uri, name: f.name }));
    for (const [, mention] of text.matchAll(/(?:^|\s)@([^\s]+)/g)) {
      const path = join(root, mention!);
      if (!existsSync(path) || mention!.endsWith("/")) continue;
      const inside = !relative(root, realpathSync(path)).startsWith(".." + sep);
      if (inside || loadConfig().external) list.push({ uri: pathToFileURL(path).href, name: mention! });
    }
    return list;
  }

  const methods: Record<string, (params: any) => Promise<unknown>> = {
    async usage() { return proxy.quota.status(); },
    async phone({ action, ip }) {
      if (action === "revoke") link.revoke();
      const code = action === "start" ? link.start(ip) : undefined;
      return { ...link.status(), code };
    },
    async plugins({ action, source, path, id }) {
      if (action === "import") importPlugin(source, path);
      else if (action) {
        changePlugin(id, action);
        await startEngine();
      }
      return plugins();
    },
    async state() {
      const config = loadConfig();
      const [provider, ...model] = config.model.split("/");
      const keys = providerKeys();
      let branch = "";
      try { branch = execFileSync("git", ["branch", "--show-current"], { cwd: root, stdio: ["ignore", "pipe", "ignore"] }).toString().trim(); } catch { /* not a repository */ }
      let sessions: any = { data: [] };
      let engineError = "";
      try {
        if (!engine) await startEngine();
        sessions = await engine!.client.session.list();
      } catch (e) { engineError = (e as Error).message; }
      return {
        engineError, slots:keySlots(), usage: proxy.quota.status(), phone: link.status(), plugins: plugins(),
        settings: { ...config, provider: uiProvider(provider!), model: model.join("/"), small: config.small?.split("/").slice(1).join("/") ?? "" },
        setup: !existsSync(join(configDir(), "helium.json")),
        hasKey: Object.fromEntries(Object.entries(KEY_ENV).filter(([, name]) => keys[name]).map(([p]) => [p, true])),
        chats: sessions.data.filter((s: any) => s.location?.directory === root).map((s: any) => ({ id: s.id, title: s.title ?? "helium" })),
        files: projectFiles(config.hideIgnored), changed: [], project: root, branch,
      };
    },
    async save({ settings, key, slot=1, remove=false }) {
      const { provider, model, small, ...rest } = settings;
      const local = provider === "ollama" ? { baseURL: "http://127.0.0.1:11434/v1", models: [model] } : loadConfig().local;
      const prefix = provider === "ollama" ? "local" : provider;
      const config = HeliumConfig.parse({
        ...Object.fromEntries(Object.entries(rest).filter(([k]) => k in HeliumConfig.shape)),
        model: `${prefix}/${model}`, small: small ? `${prefix}/${small}` : undefined, local,
      });
      if (remove) selectKey(provider,slot,true);
      else if (key) saveKey(provider,key,slot);
      else if (["openai","anthropic"].includes(provider)) selectKey(provider,slot);
      writeJson(join(configDir(), "helium.json"), config);
      await startEngine();
    },
    async history({ id }) {
      const messages: any = await engine!.client.message.list({ sessionID: id });
      return [...messages.data].sort((a: any, b: any) => a.time.created - b.time.created).flatMap((m: any) => {
        if (m.type === "user") return [{ kind: "user", text: m.text ?? "" }];
        if (m.type !== "assistant") return [];
        return (m.content ?? []).flatMap((part: any) =>
          part.type === "text" ? [{ kind: "bot", text: part.text }] : part.type === "tool" ? [{ kind: "tool", name: part.name }] : []);
      });
    },
    async send({ id, text, files, agent }) {
      const config = loadConfig();
      const [providerID, ...model] = config.model.split("/");
      if (providerID === "helium" && !proxy.quota.status().remaining)
        throw new Error("Helium · 1 000 000 / 5 ч. Лимит исчерпан.");
      const chosen = { providerID: providerID!, id: model.join("/") };
      if (!engine) await startEngine();
      const client = engine!.client;
      if (!id) {
        const session: any = await client.session.create({ location: { directory: root }, model: chosen });
        id = session.id;
        emit({ type: "session", id, title: text.slice(0, 40) });
      } else await client.session.switchModel({ sessionID: id, model: chosen });
      await client.session.switchAgent({ sessionID: id, agent: agent === "plan" ? "plan" : "build" });
      snapshots.set(id, snap(id + "-before"));
      await client.session.prompt({ sessionID: id, text: expandCommand(text), files: attachments(files, text) });
      return { id };
    },
    async permission({ id, requestID, decision }) {
      await engine!.client.permission.reply({ sessionID: id, requestID, decision: decision === "once" ? "once" : "reject" });
    },
    async stop({ id }) { await engine!.client.session.interrupt({ sessionID: id }); },
  };

  if (official) {
    try {
      const session = (await startEngine())!;
      if (!session.url.startsWith("http://127.0.0.1:")) throw Error("Unexpected GUI address");
      if (openWindow) openBrowser(session.url);
      console.log("Helium Code · OpenCode GUI · Ctrl+C to stop");
      console.log("Private local link (do not share): " + session.url);
      return await Promise.race([session.child.exited, new Promise<number>(done => {
        process.once("SIGINT", () => done(0));
        process.once("SIGTERM", () => done(0));
      })]);
    } finally {
      stopEngine();
      link.stop();
      await proxy.stop();
    }
  }

  const server = Bun.serve({
    hostname: "127.0.0.1",
    port: 0,
    idleTimeout: 0,
    maxRequestBodySize: 32 * 1024 * 1024,
    async fetch(request) {
      const url = new URL(request.url);
      // A fixed Host blocks DNS rebinding; the token blocks other pages and local users.
      if (request.headers.get("host") !== `127.0.0.1:${server.port}`) return new Response("Forbidden", { status: 403 });
      if (url.pathname === "/") return new Response(html as unknown as string, { headers: {
        "content-type": "text/html; charset=utf-8", "referrer-policy": "no-referrer",
        "content-security-policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
      } });
      if (url.pathname === "/events" && url.searchParams.get("token") === token) {
        let send: (event: object) => void;
        let ping: ReturnType<typeof setInterval>;
        return new Response(new ReadableStream({
          start(controller) {
            send = (event) => controller.enqueue(`data: ${JSON.stringify(event)}\n\n`);
            ping = setInterval(() => controller.enqueue(": ping\n\n"), 15_000);
            listeners.add(send);
          },
          cancel() { listeners.delete(send); clearInterval(ping); },
        }), { headers: { "content-type": "text/event-stream", "cache-control": "no-store" } });
      }
      if (url.pathname === "/rpc" && request.method === "POST" && request.headers.get("x-helium-token") === token) {
        try {
          const { method, params } = (await request.json()) as { method: string; params: any };
          if (!Object.hasOwn(methods, method)) throw new Error("Unknown method.");
          return Response.json({ result: (await methods[method]!(params ?? {})) ?? null, id: randomUUID() });
        } catch (error) {
          return Response.json({ error: (error as Error).message });
        }
      }
      return new Response("Not found", { status: 404 });
    },
  });

  const address = `http://127.0.0.1:${server.port}/#${token}`;
  if (bridge) {
    const output = (data: object) => console.log(JSON.stringify(data));
    listeners.add(output);
    const lines = createInterface({input: process.stdin, crlfDelay: Infinity});
    for await (const line of lines) {
      try {
        const { method, params } = JSON.parse(line);
        if (method === "quit") break;
        if (method === "browser") { openBrowser(address); continue; }
        if (!Object.hasOwn(methods, method)) throw new Error("Unknown method");
        const result = await methods[method]!(params ?? {});
        output({type:"result", method, result});
      } catch (e) { output({type:"error", message:(e as Error).message}); }
    }
  } else {
  console.log(`helium GUI: ${address}\nCtrl+C to quit.`);
  if (openWindow) openBrowser(address);
  await new Promise<void>((done) => { process.once("SIGINT", done); process.once("SIGTERM", done); });
  }
  stopEngine();
  server.stop(true);
  link.stop();
  await proxy.stop();
  return 0;
}

/** An app-style window when a Chromium browser exists, otherwise the default browser. */
function openBrowser(url: string) {
  const app = ["chromium-browser", "chromium", "google-chrome", "microsoft-edge"].map((n) => Bun.which(n)).find(Boolean);
  const command = app ? [app, `--app=${url}`] : process.platform === "win32" ? ["cmd", "/c", "start", "", url]
    : [process.platform === "darwin" ? "open" : "xdg-open", url];
  try { Bun.spawn(command, { stdio: ["ignore", "ignore", "ignore"] }).unref(); } catch { /* the address is printed */ }
}
