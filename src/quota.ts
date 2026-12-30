import { Database } from "bun:sqlite";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { stateDir } from "./paths.ts";

export const LIMIT = 1_000_000;
export const WINDOW = 5 * 60 * 60 * 1000;
export type Device = "pc" | "phone";
export type Usage = {
  limit: number; used: number; reserved: number; remaining: number;
  pc: number; phone: number; nextAt: number | null; estimated: boolean;
};
export class OverQuota extends Error {
  constructor(public usage: Usage, public retryAt: number | null) {
    super(retryAt ? "Helium: лимит 1 000 000 токенов за 5 ч. Повторите после " + new Date(retryAt).toISOString()
      : "Helium: запрос слишком большой. Сократите контекст.");
  }
}

function counterPath() {
  const dir = stateDir();
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  return join(dir, "usage.sqlite");
}

/** A single PC profile owns one ledger. No prompts, keys, device IDs or responses are stored. */
export class Quota {
  private db: Database;
  constructor(path = counterPath(), private now: () => number = Date.now) {
    this.db = new Database(path, { create: true, strict: true });
    this.db.exec(`PRAGMA busy_timeout=5000;
      PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS charges(
        id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, device TEXT NOT NULL,
        tokens INTEGER NOT NULL, pending INTEGER NOT NULL, estimated INTEGER NOT NULL);
      CREATE INDEX IF NOT EXISTS charges_at ON charges(at);`);
  }
  close() { this.db.close(); }
  status(): Usage {
    const row = this.db.query(`SELECT
      coalesce(sum(CASE WHEN pending=1 THEN tokens ELSE 0 END),0) reserved,
      coalesce(sum(CASE WHEN device='pc' AND pending=0 THEN tokens ELSE 0 END),0) pc,
      coalesce(sum(CASE WHEN device='phone' AND pending=0 THEN tokens ELSE 0 END),0) phone,
      coalesce(max(estimated),0) estimate, min(at) first
      FROM charges WHERE at>?`).get(this.now() - WINDOW) as any;
    const used = row.pc + row.phone;
    return { limit: LIMIT, used, pc: row.pc, phone: row.phone, reserved: row.reserved,
      remaining: Math.max(0, LIMIT - used - row.reserved), estimated: !!row.estimate,
      nextAt: row.first == null ? null : row.first + WINDOW };
  }

  /** BEGIN IMMEDIATE serializes check + reservation across GUI, CLI, Duet and linked phones.
   * If a process crashes mid-call the reservation expires naturally, never silently refunded. */
  reserve(device: Device, input: number, requested: number) {
    return this.db.transaction(() => {
      const now = this.now();
      this.db.run("DELETE FROM charges WHERE at<=?", [now - WINDOW]);
      const state = this.status();
      const output = Math.min(requested, state.remaining - input);
      if (output < 1) {
        let needed = input + 1 + state.used + state.reserved - LIMIT;
        let retryAt: number | null = null;
        for (const row of this.db.query("SELECT at,tokens FROM charges ORDER BY at").all() as any[]) {
          needed -= row.tokens;
          if (needed <= 0) { retryAt = row.at + WINDOW; break; }
        }
        throw new OverQuota(state, retryAt);
      }
      const result = this.db.run("INSERT INTO charges VALUES(NULL,?,?,?,?,0)", [now, device, input + output, 1]);
      return { id: Number(result.lastInsertRowid), output };
    }).immediate();
  }
  settle(id: number, tokens: number, estimated = false) {
    if (!Number.isSafeInteger(tokens) || tokens < 0) throw new Error("Invalid token count");
    if (tokens === 0) this.db.run("DELETE FROM charges WHERE id=? AND pending=1", [id]);
    else this.db.run("UPDATE charges SET tokens=?, pending=0, estimated=?, at=? WHERE id=? AND pending=1",
      [tokens, estimated ? 1 : 0, this.now(), id]);
  }
}

export function usageTokens(data: any) {
  const usage = data?.usage;
  const total = usage?.total_tokens;
  const sum = (usage?.prompt_tokens ?? usage?.input_tokens) + (usage?.completion_tokens ?? usage?.output_tokens);
  const known = [total, sum].filter(n => Number.isSafeInteger(n) && n > 0);
  if (known.length) return { tokens: Math.max(...known), estimated: false };
  return null;
}
