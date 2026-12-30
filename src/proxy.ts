/**
 * Local shim between the engine and the Helium backend.
 * The backend drops "stream" but forwards "stream_options", which OpenAI rejects, so the request goes
 * out without both and the complete answer is turned back into the event stream the engine expects.
 */
import { HELIUM_BASE_URL } from "./config.ts";

const sse = (chunks: unknown[]) =>
  new Response(chunks.map((c) => `data: ${JSON.stringify(c)}\n\n`).join("") + "data: [DONE]\n\n",
    { headers: { "content-type": "text/event-stream", "cache-control": "no-store" } });
const fail = (status: number, message: string) => Response.json({ error: { message } }, { status });

export function toStream(body: any): unknown[] {
  const choice = body.choices?.[0];
  // Some simple backends answer {response|content|text: "..."} instead of the OpenAI shape.
  const plain = [body.response, body.content, body.text].find((v) => typeof v === "string");
  const message = choice?.message ?? (plain !== undefined ? { content: plain } : undefined);
  if (!message) throw new Error("The backend reply has no choices[0].message.");
  const base = { id: body.id ?? "helium", object: "chat.completion.chunk", created: body.created ?? Math.floor(Date.now() / 1000), model: body.model ?? "gpt-6-luna" };
  const calls = message.tool_calls?.map((call: any, index: number) => ({ index, ...call }));
  return [
    { ...base, choices: [{ index: 0, delta: { role: "assistant", content: message.content ?? "", ...(calls?.length ? { tool_calls: calls } : {}) } }] },
    { ...base, choices: [{ index: 0, delta: {}, finish_reason: choice?.finish_reason ?? (calls?.length ? "tool_calls" : "stop") }], ...(body.usage ? { usage: body.usage } : {}) },
  ];
}

import { Quota, OverQuota, usageTokens, type Device } from "./quota.ts";

/** Only this function contacts the Helium backend. Never forward a phone pairing token upstream. */
export async function completion(request: Request, quota: Quota, device: Device, authorization: string,
  upstream = process.env.HELIUM_BASE_URL ?? HELIUM_BASE_URL) {
  let body: Record<string, any>;
  try { body = await request.json() as any; } catch { return fail(400, "Invalid JSON."); }
  if (body?.model !== "gpt-6-luna" || (body.n != null && body.n !== 1))
    return fail(400, "Only one GPT 6 Luna completion is supported.");
  const wantsStream = body.stream === true;
  delete body.stream;
  delete body.stream_options;
  // Conservative admission bound for text + tool schemas, then charge reported usage exactly.
  const input = Buffer.byteLength(JSON.stringify(body)) + 128;
  const outputField = Object.hasOwn(body, "max_completion_tokens") ? "max_completion_tokens" : "max_tokens";
  const wanted = body[outputField] ?? 8192;
  if (!Number.isSafeInteger(wanted) || wanted < 1) return fail(400, "Invalid max_tokens.");
  let hold;
  try {
    hold = quota.reserve(device, input, wanted);
  } catch (e) {
    if (!(e instanceof OverQuota)) throw e;
    const headers = new Headers({ "cache-control": "no-store" });
    if (e.retryAt) headers.set("retry-after", String(Math.max(1, Math.ceil((e.retryAt - Date.now()) / 1000))));
    return Response.json({ error: { message: e.message, code: "helium_limit" }, quota: e.usage, retryAt: e.retryAt },
      { status: e.retryAt ? 429 : 413, headers });
  }
  if (outputField === "max_completion_tokens") delete body.max_tokens;
  body[outputField] = hold.output;
  let reply: Response, data: any;
  try {
    reply = await fetch(upstream.replace(/\/+$/, "") + "/chat/completions", {
      method: "POST", redirect: "error", headers: { "content-type": "application/json", authorization },
      body: JSON.stringify(body), signal: AbortSignal.timeout(240_000),
    });
    try { data = await reply.json(); } catch { data = null; }
  } catch {
    // The provider may already have processed a timed-out request.
    quota.settle(hold.id, input + hold.output, true);
    return fail(502, "Helium backend is unreachable. The reservation counts for 5h.");
  }
  const usage = usageTokens(data);
  if (usage) quota.settle(hold.id, usage.tokens);
  else if (!reply.ok || data?.error) quota.settle(hold.id, 0);
  else if (!data) quota.settle(hold.id, input + hold.output, true);
  else {
    const value = data.choices?.[0]?.message ?? data.response ?? data.content ?? data.text ?? data;
    quota.settle(hold.id, input + Buffer.byteLength(JSON.stringify(value)), true);
  }
  if (!data) return fail(502, "Helium backend returned no JSON.");
  if (!reply.ok || data.error)
    return fail(reply.ok ? 400 : reply.status, data.error?.message ?? (typeof data.error === "string" ? data.error : data.message ?? "Backend error."));
  if (!wantsStream) return Response.json(data);
  try { return sse(toStream(data)); } catch (error) { return fail(502, (error as Error).message); }
}

export function startProxy(upstream = process.env.HELIUM_BASE_URL ?? HELIUM_BASE_URL) {
  const quota = new Quota();
  const server = Bun.serve({
    hostname: "127.0.0.1", port: 0, idleTimeout: 255,
    async fetch(request) {
      if (request.method !== "POST" || new URL(request.url).pathname !== "/v1/chat/completions")
        return fail(404, "Not found.");
      if (request.headers.has("origin")) return fail(403, "Forbidden.");
      return completion(request, quota, "pc", request.headers.get("authorization") ?? "", upstream);
    },
  });
  return { url: `http://127.0.0.1:${server.port}/v1`, quota,
    stop: async () => { await server.stop(false); quota.close(); } };
}
