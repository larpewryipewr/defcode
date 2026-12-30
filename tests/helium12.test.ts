import { expect, test, afterEach, beforeEach } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { execFileSync } from "node:child_process";
import { LIMIT, Quota, WINDOW, OverQuota } from "../src/quota.ts";
import { completion } from "../src/proxy.ts";
import { phoneLink } from "../src/link.ts";
import { expandCommand, importPlugin, plugins, enginePlugins, changePlugin } from "../src/plugins.ts";
import { commit, DEFAULT_EMAIL, credit } from "../src/credit.ts";
import { engineEnv, loadConfig } from "../src/config.ts";

let dir: string;
const original = { ...process.env };
beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), "h12-"));
  process.env.HELIUM_HOME = dir;
});
afterEach(() => {
  for (const k of ["HELIUM_HOME","HELIUM_API_KEY","HELIUM_BASE_URL"]) {
    if (original[k] === undefined) delete process.env[k]; else process.env[k] = original[k];
  }
  rmSync(dir, { recursive: true, force: true });
});

test("shared SQLite reservations, restart, exact rolling 5h boundary", () => {
  let now = 100;
  const path = join(dir, "usage.sqlite");
  const a = new Quota(path, () => now), b = new Quota(path, () => now);
  const first = a.reserve("pc", 100, LIMIT);
  expect(first.output).toBe(LIMIT-100);
  expect(() => b.reserve("phone", 1, 1)).toThrow(OverQuota);
  a.settle(first.id, 810_000);
  now += 1000;
  b.settle(b.reserve("phone", 1000, 189_000).id, 190_000);
  a.close(); b.close();
  const c = new Quota(path, () => now);
  expect(c.status()).toMatchObject({ remaining: 0, pc: 810_000, phone: 190_000 });
  for (const who of ["pc","phone"] as const) expect(() => c.reserve(who, 1, 1)).toThrow(OverQuota);
  now = 100 + WINDOW;
  expect(c.status().remaining).toBe(810_000);
  now += 1000;
  expect(c.status().remaining).toBe(LIMIT);
  c.close();
});

const req = () => new Request("http://localhost/v1/chat/completions", { method:"POST",
  body: JSON.stringify({ model:"gpt-6-luna", messages:[{role:"user",content:"test"}] }) });
test("simultaneous PC and Android admission, cap, refund failures, estimate missing usage", async () => {
  const q = new Quota(":memory:");
  q.settle(q.reserve("pc", 10, LIMIT).id, LIMIT - 900);
  let called=0;
  const server = Bun.serve({ port:0, hostname:"127.0.0.1", async fetch(r) {
    called++;
    const data:any = await r.json();
    expect(data.max_tokens).toBeLessThan(900);
    return called === 1 ? Response.json({error:"failed"},{status:400}) : Response.json({response:"ok"});
  }});
  try {
    const url = "http://127.0.0.1:"+server.port;
    const calls = await Promise.all([completion(req(),q,"pc","",url),completion(req(),q,"phone","",url)]);
    expect(calls.map(r=>r.status)).toEqual([400,429]);
    expect(called).toBe(1);
    expect(q.status().remaining).toBe(900);
    await completion(req(),q,"phone","",url);
    expect(q.status().estimated).toBe(true);
    expect(q.status().phone).toBeGreaterThan(0);
  } finally { server.stop(true); q.close(); }
});

test("paired phone uses PC key over TLS, quota refusal reaches neither upstream nor BYOK", async () => {
  const q = new Quota();
  let called=0;
  const fake=Bun.serve({ hostname:"127.0.0.1", port:0, fetch(r){
    called++;
    expect(r.headers.get("authorization")).toBe("Bearer mock-pc-key");
    return Response.json({ response:"ok", usage:{prompt_tokens:800,completion_tokens:200} });
  }});
  process.env.HELIUM_BASE_URL="http://127.0.0.1:"+fake.port;
  process.env.HELIUM_API_KEY="mock-pc-key";
  const link=phoneLink(q);
  try {
    const code=link.start("127.0.0.1");
    expect(code.includes("mock-pc-key")).toBe(false);
    const pin=code.split(":")[2]!;
    const ca=JSON.parse(readFileSync(join(dir,"config","phone.json"),"utf8")).cert;
    const call=async (path:string,token=pin) => fetch("https://127.0.0.1:47821/"+path,{
      method:"POST", headers:{authorization:"Bearer "+token}, body:await req().text(), tls:{ca}, proxy:null as any
    });
    expect((await call("usage","bad")).status).toBe(401);
    expect((await call("rpc")).status).toBe(404);
    expect((await call("chat/completions")).status).toBe(200);
    expect(q.status().phone).toBe(1000);
    q.settle(q.reserve("pc", 50, LIMIT).id,LIMIT-1000);
    expect((await call("chat/completions")).status).toBe(429);
    expect((await completion(req(),q,"pc","")).status).toBe(429);
    expect(await (await call("usage")).json()).toMatchObject({remaining:0});
    expect(called).toBe(1);
    link.revoke();
    expect(link.status().host).toBe("");
  } finally { link.stop(); fake.stop(true); q.close(); }
},15000);

function file(name:string, data:string) {
  const path=join(dir, name);
  mkdirSync(join(path,".."),{recursive:true});writeFileSync(path,data);return path;
}
test("import plugins disabled, opt in only, incompatible hooks skipped and removal leaves originals", () => {
  const script=file("hello.ts","throw Error('must not execute on import')");
  const a=importPlugin("opencode",script);
  file("first/skills/pr/SKILL.md","---\nname: pr\ndescription: Check PR\n---\nReview");
  const b=importPlugin("codex",file("first/.codex-plugin/plugin.json",'{"name":"first","skills":"./skills/"}'));
  file("second/commands/build.md","---\ndescription: Build\n---\nBuild $ARGUMENTS");
  file("second/commands/unsafe.md","!\x60whoami\x60");
  file("second/.claude-plugin/plugin.json",'{"name":"second","hooks":{}}');
  const c=importPlugin("claude",join(dir,"second"));
  expect(plugins()).toHaveLength(3);
  expect(enginePlugins()).toEqual({plugins:[],skills:[],commands:{}});
  for (const id of [a,b,c]) changePlugin(id,"enable");
  const config=JSON.parse(engineEnv(loadConfig()).OPENCODE_CONFIG_CONTENT);
  expect(readFileSync(join(config.plugins[0], "index.ts"), "utf8")).toContain("hello.ts");
  expect(config.skills).toEqual([join(dir,"first","skills")]);
  expect(config.commands).toEqual({"claude-second-build":{template:"Build $ARGUMENTS"}});
  expect(expandCommand("/claude-second-build app")).toBe("Build app");
  changePlugin(a,"disable"); changePlugin(a,"remove");
  expect(enginePlugins().plugins).toEqual([]);
  expect(readFileSync(script,"utf8")).toContain("throw");
  expect(() => importPlugin("codex",file("bad/plugin.json",'{"skills":"../first"}'))).toThrow();
});

test("Git commits preserve author and contain exactly one Helium Code trailer",()=>{
  const git=(...args:string[])=>execFileSync("git",args,{cwd:dir,encoding:"utf8"});
  git("init","-q");git("config","user.name","Example");git("config","user.email","user@example.invalid");
  file("lib","1");git("add","lib");commit("Add file",DEFAULT_EMAIL,dir);
  expect(git("log","-1","--format=%an")).toBe("Example\n");
  expect(git("log","-1","--format=%B")).toContain("\n\n"+credit());
  file("lib","2");git("add","lib");commit("Edit\n\n"+credit(),DEFAULT_EMAIL,dir);
  expect(git("log","-1","--format=%B").split(credit())).toHaveLength(2);
  expect(()=>credit("bad\nname")).toThrow();
});

import { saveKey, selectKey, keySlots, providerKeys } from "../src/config.ts";
test("separate key slots, switch, remove, no secret in UI metadata",()=>{
  for (const p of ["openai","anthropic"]) {
    const name=p.toUpperCase()+"_API_KEY";
    process.env[name]="env";
    saveKey(p,"private-"+p,2);
    expect(providerKeys()[name]).toBe("private-"+p);
    expect(JSON.stringify(keySlots())).not.toContain("private-");
    selectKey(p,1);
    expect(providerKeys()[name]).toBe("env");
    selectKey(p,2);
    selectKey(p,2,true);
    expect(()=>selectKey(p,2)).toThrow();
    expect(providerKeys()[name]).toBe("env");
    if(original[name])process.env[name]=original[name];else delete process.env[name];
  }
});
