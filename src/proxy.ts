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

export function startProxy(upstream = process.env.HELIUM_BASE_URL ?? HELIUM_BASE_URL) {
  const server = Bun.serve({
    hostname: "127.0.0.1",
    port: 0,
    idleTimeout: 255,
    async fetch(request) {
      const path = new URL(request.url).pathname;
      if (request.method !== "POST" || !path.endsWith("/chat/completions")) return fail(404, "Not found.");
      const body = (await request.json()) as Record<string, unknown>;
      const wantsStream = body.stream === true;
      delete body.stream;
      delete body.stream_options;
      let reply: Response;
      try {
        reply = await fetch(upstream.replace(/\/+$/, "") + "/chat/completions", {
          method: "POST",
          headers: { "content-type": "application/json", authorization: request.headers.get("authorization") ?? "" },
          body: JSON.stringify(body),
          signal: AbortSignal.timeout(600_000),
        });
      } catch (error) {
        return fail(502, `Helium backend is unreachable: ${(error as Error).message}`);
      }
      const text = await reply.text();
      let data: any;
      try { data = JSON.parse(text); } catch { return fail(502, `Helium backend returned HTTP ${reply.status}, not JSON.`); }
      if (!reply.ok || data.error)
        return fail(reply.ok ? 400 : reply.status, data.error?.message ?? (typeof data.error === "string" ? data.error : data.message ?? "Backend error."));
      if (!wantsStream) return Response.json(data);
      try { return sse(toStream(data)); } catch (error) { return fail(502, (error as Error).message); }
    },
  });
  return { url: `http://127.0.0.1:${server.port}/v1`, stop: () => server.stop(true) };
}
