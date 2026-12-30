import { execFileSync } from "node:child_process";

// Reserved domain: never claim another person's GitHub identity.
export const DEFAULT_EMAIL = "noreply@helium-code.invalid";
export function credit(email: string = DEFAULT_EMAIL) {
  if (!/^[\w.+-]+@[a-z0-9.-]+\.[a-z]{2,}$/i.test(email)) throw new Error("Invalid co-author email");
  return `Co-authored-by: Helium Code <${email}>`;
}
export function commit(message: string, email: string, cwd = process.cwd()) {
  if (!message.trim()) throw new Error("Usage: helium commit -m <message>");
  const trailer = credit(email);
  const existing = message.split(/\r?\n/).some(line => /^Co-authored-by:\s*Helium Code\s*</i.test(line));
  // Git uses the user's normal author, index, signing preferences and hooks.
  return execFileSync("git", ["commit", "-m", message, ...(!existing ? ["--trailer", trailer] : [])],
    { cwd, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
}
