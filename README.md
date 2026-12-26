# helium 1.0 (Based on OpenCode 2.6.7)

Desktop GUI: `helium gui [project]`. Android: `android/`. Both use `ui/index.html`. [Release notes](docs/release-1.0.md). Release builds compile the engine from OpenCode v2.6.7 with `scripts/brand-engine.ts` (MIT); `bun run` from source uses the unbranded npm engine.


```
helium CLI / UI ──► Duet orchestrator ──► adapters ──► helium (bundled OpenCode 2.6.7) | opencode | claude | codex | custom
      │                    │
      │                    ├─ handoff: task + previous report + diff from the base
      │                    └─ git: disposable worktree + one snapshot per step
      └─ config: own folders, BYOK keys, built-in "helium" provider (GPT 6 Luna only)
```

| File | Role |
|---|---|
| `src/schema.ts` | Pipeline schema, 1–5 steps (`helium duet schema` prints JSON Schema) |
| `src/duet.ts` | Run, resume, rollback, apply; events for the UI (`--json` = NDJSON) |
| `src/handoff.ts` | Prompt passed between steps |
| `src/git.ts` | Snapshots in `refs/helium/<run>/<n>` |
| `src/adapters.ts` | Headless invocation, output parsing, per-CLI environment |
| `src/process.ts` | Streaming, hard and idle timeouts, process-tree kill |
| `src/config.ts`, `src/paths.ts`, `src/migrate.ts` | 1.0 settings, isolation from 0.3.x, migration |
| `src/proxy.ts` | Removes `stream` / `stream_options` for the Helium backend and re-streams the answer |
| `src/gui/server.ts`, `ui/`, `android/` | Desktop and Android GUI |
| `src/themes.ts` | Terminal themes |
| `legacy-gateway/` | "DefCode закрыт" stub for old clients |

## Quick start

Requires Bun, Git, and whichever CLIs your pipeline uses.

```
bun install && bun link
export HELIUM_API_KEY=...        # or: helium auth set helium
helium                           # chat, GPT 6 Luna
helium duet run examples/duet.json "add input validation"
helium duet apply <run>          # nothing touches your files before this
helium duet rollback <run> 2     # state after step 2
helium duet resume <run> 3       # rerun from step 3
```

The example uses `claude`, `codex` and `opencode`: install them and set their keys, or change the adapters.

## The Helium key

It is not in the source. `HELIUM_BUILD_KEY=... bun run build` puts it into the binary so GPT 6 Luna works at once, **but anyone with the binary can extract it, and agents running in the helium step can read it**. Limit usage on the backend (quota per install, only `gpt-6-luna`, key rotation). The client-side model restriction can be edited by the user.

## Limits

- A worktree protects your files from edits; it is not a sandbox. Agents can still reach the rest of the disk, the network and the shared `.git`.
- A pipeline file can run commands (`custom`, `setup`). Treat it like a script.
- Ignored files (`node_modules`, `.env`) are not in the worktree; use `"setup": ["bun","install"]`.
- Claude write steps use `acceptEdits`; allow commands with `"extraArgs": ["--allowedTools", "Bash(bun test:*)"]`.
- `migrate` carries provider, model, local URL, language and theme. Keys are entered again.
