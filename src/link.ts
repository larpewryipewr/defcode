import { execFileSync } from "node:child_process";
import { randomBytes, timingSafeEqual } from "node:crypto";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { networkInterfaces, tmpdir } from "node:os";
import { join } from "node:path";
import { configDir } from "./paths.ts";
import { providerKeys, readJson, writeJson } from "./config.ts";
import { completion } from "./proxy.ts";
import type { Quota } from "./quota.ts";

const privateIP = /^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)/;
export function addresses() {
  try { return Object.values(networkInterfaces()).flatMap(items => items ?? [])
    .filter(x => x.family === "IPv4" && !x.internal && privateIP.test(x.address)).map(x => x.address).concat("127.0.0.1"); } catch { return ["127.0.0.1"]; }
}
const file = () => join(configDir(), "phone.json");
type Pair = { host: string; token: string; cert: string; key: string; until: number };
function identity(host: string): Pair {
  if (existsSync(file())) {
    const saved = readJson(file()) as Pair;
    if (saved.host === host && saved.until > Date.now()) return saved;
  }
  const tmp = mkdtempSync(join(tmpdir(), "helium-tls-"));
  try {
    const ssl = Bun.which("openssl") ?? (process.platform === "win32" ?
      join(process.env.ProgramFiles || "C:\\Program Files", "Git", "usr", "bin", "openssl.exe") : "openssl");
    execFileSync(ssl, ["req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
      "-nodes", "-days", "90", "-subj", "/CN=Helium PC", "-addext", "subjectAltName=IP:" + host,
      "-keyout", "private.pem", "-out", "cert.pem"], { cwd: tmp, stdio: "ignore" });
    const data = { host, token: randomBytes(32).toString("hex"),
      cert: readFileSync(join(tmp, "cert.pem"), "utf8"), key: readFileSync(join(tmp, "private.pem"), "utf8"),
      until: Date.now() + 89 * 86400_000 };
    writeJson(file(), data);
    return data;
  } catch {
    throw new Error("Не удалось создать сертификат. Проверьте OpenSSL 1.1.1+ и права доступа к настройкам.");
  } finally { rmSync(tmp, { recursive: true, force: true }); }
}

/** Opt-in LAN service. No shell, project, arbitrary URL, file or other provider endpoints. */
export function phoneLink(quota: Quota) {
  let active: { code: string; host: string; close: () => void } | undefined;
  function stop() { active?.close(); active = undefined; }
  function status() { return { addresses: addresses(), host: active?.host ?? "" }; }
  function start(ip?: string) {
    const host = ip || addresses()[0];
    if (!host || !addresses().includes(host)) throw new Error("Подключите ПК к локальной сети и выберите его IPv4.");
    if (!providerKeys().HELIUM_API_KEY) throw new Error("Сначала сохраните ключ Helium на ПК.");
    if (active?.host === host) return active.code;
    stop();
    const pair = identity(host);
    const auth = Buffer.from("Bearer " + pair.token);
    const server = Bun.serve({
      hostname: host, port: 47821, tls: { key: pair.key, cert: pair.cert },
      maxRequestBodySize: 1_100_000, idleTimeout: 255,
      async fetch(request) {
        const supplied = Buffer.from(request.headers.get("authorization") ?? "");
        if (request.method !== "POST" || request.headers.has("origin") ||
            auth.length !== supplied.length || !timingSafeEqual(auth, supplied) || Date.now() > pair.until)
          return Response.json({ error: { message: "Подключите телефон заново." } }, { status: 401 });
        if (!existsSync(file()) || (readJson(file()) as Pair).token !== pair.token)
          return Response.json({ error: { message: "Код отозван." } }, { status: 401 });
        const path = new URL(request.url).pathname;
        if (path === "/usage") return Response.json(quota.status(), { headers: { "cache-control": "no-store" } });
        if (path !== "/chat/completions") return new Response(null, { status: 404 });
        const key = providerKeys().HELIUM_API_KEY;
        if (!key) return Response.json({ error: { message: "Нет ключа Helium на ПК." } }, { status: 403 });
        // Android only sends text chat. Do not expose the engine's tool parameters.
        const payload: any = await request.json().catch(() => null);
        const messages = payload?.messages;
        if (!Array.isArray(messages) || !messages.length || messages.some(m =>
          typeof m?.content !== "string" || !["system","assistant","user"].includes(m.role)))
          return new Response(null, { status: 400 });
        return completion(new Request(request.url, { method: "POST", body: JSON.stringify({
          messages: messages.map(({ role, content }) => ({ role, content })), model: "gpt-6-luna",
        }) }), quota, "phone", "Bearer " + key);
      },
    });
    const certificate = pair.cert.replace(/-----[^-]+-----|\s/g, "");
    active = { host, code: ["HC12", host, pair.token, certificate].join(":"), close: () => { void server.stop(true); } };
    return active.code;
  }
  return { status, start, stop, revoke() { stop(); rmSync(file(), { force: true }); } };
}
