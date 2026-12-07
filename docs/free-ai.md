# DefCode Free AI 1.0

A sponsor runs the gateway and pays the upstream provider. Clients use revocable, per-user DefCode invitations. They never receive the sponsor's OpenRouter key. The source distribution has no default public endpoint.

## Run a private deployment

Install DefCode and Gunicorn in an isolated Python environment. Set the following variables using the hosting platform's secret manager.

| Variable | Purpose |
| --- | --- |
| `OPENROUTER_API_KEY` | Restricted, revocable upstream service credential |
| `DEFCODE_ACCOUNT_HASHES` | JSON object with account IDs as keys and SHA-256 digests of unique invitations as values |
| `DEFCODE_USAGE_DB` | SQLite file in a private persistent directory |
| `DEFCODE_DAILY_GLOBAL_TOKENS` | Required shared UTC day token budget |
| `DEFCODE_FIVE_HOURS_TOKENS` | Per-user 5-hour budget, defaults to 900000 |
| `DEFCODE_WEEK_TOKENS` | Per-user UTC week budget, defaults to 20000000 |

Generate unique high-entropy invitations with Python's `secrets.token_urlsafe(32)`. Give each invitation only to its recipient. Store its SHA-256 digest on the server. Remove or replace the digest to revoke the invitation.

```sh
python -m pip install . gunicorn
gunicorn --bind 127.0.0.1:8000 --workers 2 --threads 4 --timeout 120 'defcode.free_gateway:create_app()'
```

Terminate HTTPS at a reverse proxy without buffering SSE responses. Use the same SQLite volume for every worker on one server. Configure per-account ingress limits, response time limits and an upstream account spending cap before opening registrations. Store no request bodies or Authorization headers in proxy logs.

## Connect

[Apply for a DefCode Free AI invitation](https://def-code-join.base44.app/). After approval, use the gateway URL and your personal invitation from Def Group. Run `defcode free access` or `defcode-rs free access` to see the link again.

```sh
defcode free https://your-gateway.example
defcode key
defcode models
defcode limits
defcode ask --stream "Explain Rust borrowing with an example"
```

Enter the gateway invitation at the hidden `key` prompt, or set `DEFCODE_FREE_TOKEN` in the local environment. The Desktop and Android settings accept the gateway base URL and invitation. Other providers use their own credentials and do not access the Free AI ledger.

## API

Each request includes `Authorization: Bearer <invitation>`. The gateway exposes `GET /v1/models`, `GET /v1/usage`, and `POST /v1/chat/completions`. The chat payload accepts a model ID or `auto`, up to 64 text messages, and `max_tokens` up to 8192. Replies are OpenAI-style SSE chunks, ending with `[DONE]`, with token usage when provided by upstream. The `X-DefCode-Model` header identifies the selected model. Catalog responses report absent requested IDs under `unavailable`. Explicit model selections never fall back to another ID.

`/v1/usage` returns `five_hours` and `week`, each with `used`, `limit`, `remaining`, and Unix seconds `reset_at`. Exhausted reservations return HTTP 429 with `window`. The weekly window starts Monday UTC. The 5-hour windows align to UTC epoch increments.

SQLite serializes reservations across concurrent requests. The gateway holds estimated input plus the requested maximum output before contacting upstream and reconciles against reported totals. If usage is missing or generation is cancelled, the reservation is retained. The reservation is a conservative estimate, so the upstream billing cap is still necessary. Public traffic needs operational monitoring and ledger retention management.

## Availability and cost

The gateway prefers `z-ai/glm-5.3-flash`, `deepseek/deepseek-v4-flash-0731`, then `qwen/qwen4-35b-a3b` in automatic mode, among models currently advertised by OpenRouter. All three appeared in the catalog on 7 December 2026. Older exact IDs remain selectable if advertised.

For the original DeepSeek Flash and Qwen models, previously listed input/output prices were USD 0.09/0.18 and USD 0.06/0.36 per million tokens respectively, excluding extras. At 20 million tokens, the output-only estimate is USD 3.60 or 7.20 per user per week, and around USD 360–720 per week for 100 fully used accounts. One 900K output-only window costs up to USD 0.324 at those rates. Confirm prices, provider terms and available funding before a public launch. At present, Free AI accepts text, including extracted text from supported files.
