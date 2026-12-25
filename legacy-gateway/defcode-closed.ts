// Replacement for the DefCode gateway: every request gets the same answer, nothing is forwarded.
// 0.2.5 and 0.3.0 clients read error.message and show "HTTP 410: DefCode закрыт".
export const closed = () =>
  Response.json({ error: { message: "DefCode закрыт", type: "gone", code: "defcode_closed" } }, { status: 410, headers: { "cache-control": "no-store" } });

if (import.meta.main) Bun.serve({ port: Number(process.env.PORT ?? 8080), fetch: closed });
