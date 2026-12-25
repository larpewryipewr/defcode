import { spawn } from "cross-spawn"; // handles the .cmd shims npm creates on Windows
import { execFileSync } from "node:child_process";
import { StringDecoder } from "node:string_decoder";

export interface ExecOptions {
  command: string; args: string[]; cwd: string; env: Record<string, string>;
  input?: string; timeoutMs: number; idleMs: number; signal?: AbortSignal;
  onLine?: (line: string, stream: "stdout" | "stderr") => void;
}
export interface ExecResult { code: number | null; reason: "exit" | "timeout" | "idle" | "abort"; stderr: string }

const MAX_LINE = 4_000_000;
export const sanitize = (text: string) => text.replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, "").replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f]/g, "");

export function exec(options: ExecOptions): Promise<ExecResult> {
  return new Promise((resolve, reject) => {
    if (options.signal?.aborted) return resolve({ code: null, reason: "abort", stderr: "" });
    const windows = process.platform === "win32";
    // A process group on POSIX, so tools started by the agent die with it.
    const child = spawn(options.command, options.args, { cwd: options.cwd, env: options.env, detached: !windows, stdio: "pipe" });
    let reason: ExecResult["reason"] = "exit";
    let stderr = "";
    let killTimer: ReturnType<typeof setTimeout> | undefined;

    const signalTree = (signal: NodeJS.Signals) => {
      if (!child.pid) return;
      try {
        if (windows) execFileSync("taskkill", ["/pid", String(child.pid), "/t", "/f"], { stdio: "ignore" });
        else process.kill(-child.pid, signal);
      } catch { /* already gone */ }
    };
    const stop = (why: ExecResult["reason"]) => {
      if (reason !== "exit") return;
      reason = why;
      signalTree("SIGTERM");
      killTimer = setTimeout(() => signalTree("SIGKILL"), 3000);
    };
    const hard = setTimeout(() => stop("timeout"), options.timeoutMs);
    let idle = setTimeout(() => stop("idle"), options.idleMs);
    const abort = () => stop("abort");
    options.signal?.addEventListener("abort", abort, { once: true });

    const flushers: (() => void)[] = [];
    for (const stream of ["stdout", "stderr"] as const) {
      const decoder = new StringDecoder("utf8");
      let buffer = "";
      child[stream]!.on("data", (chunk: Buffer) => {
        clearTimeout(idle);
        idle = setTimeout(() => stop("idle"), options.idleMs);
        buffer += decoder.write(chunk);
        const lines = buffer.split(/\r?\n/);
        buffer = lines.pop()!.slice(-MAX_LINE);
        for (const line of lines) {
          if (stream === "stderr") stderr = (stderr + line + "\n").slice(-4000);
          options.onLine?.(line, stream);
        }
      });
      flushers.push(() => {
        const rest = buffer + decoder.end();
        if (!rest) return;
        if (stream === "stderr") stderr = (stderr + rest).slice(-4000);
        options.onLine?.(rest, stream);
      });
    }
    const cleanup = () => {
      clearTimeout(hard); clearTimeout(idle); clearTimeout(killTimer);
      options.signal?.removeEventListener("abort", abort);
    };
    child.on("error", (error) => { cleanup(); reject(new Error(`Cannot start ${options.command}: ${error.message}`)); });
    // Leftover grandchildren would keep the pipes open, so end the group when the agent exits.
    child.on("exit", () => signalTree("SIGKILL"));
    child.on("close", (code) => { cleanup(); flushers.forEach((f) => f()); resolve({ code, reason, stderr }); });
    child.stdin!.on("error", () => {}); // the CLI may exit without reading
    child.stdin!.end(options.input ?? "");
  });
}
