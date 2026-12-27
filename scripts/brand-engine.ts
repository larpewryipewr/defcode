// Rebrands a checkout of anomalyco/opencode (tag v2.6.7, MIT) as helium. Every replacement must match,
// so a different engine version fails the build instead of shipping half-renamed.
const root = Bun.argv[2];
if (!root) throw new Error("usage: bun scripts/brand-engine.ts <opencode checkout>");
const VERSION = "1.0 (Based on OpenCode 2.6.7)";

async function edit(file: string, from: string | RegExp, to: string) {
  const path = `${root}/packages/tui/src/${file}`;
  const text = await Bun.file(path).text();
  const next = text.replaceAll(from as string, to);
  if (next === text) throw new Error(`Nothing to replace in ${file}: ${from}`);
  await Bun.write(path, next);
}

const logo = `export const logo = {
  left: ["▄                        ", "█▀▀▄ █▀▀█ █    ▀", "█__█ █^^^ █    █", "▀~~▀ ▀▀▀▀ ▀▀▀▀ ▀"],
  right: ["          ", "█  █ █▀█▀█", "█__█ █_█_█", "▀▀▀▀ ▀ ▀ ▀"],
}`;
await edit("logo.ts", /export const logo = \{[\s\S]*?\n\}/g, logo.replace("▄                        ", "▄               "));
await edit("feature-plugins/home/footer.tsx", "{props.context.app.version}</text>", `${VERSION}</text>`);
await edit("component/error-component.tsx", "OpenCode {app.version}", `helium ${VERSION}`);
await edit("app.tsx", 'setTerminalTitle(renderer, "OpenCode")', 'setTerminalTitle(renderer, "helium")');
await edit("routes/session/permission.tsx", "Tell OpenCode what", "Tell helium what");
await edit("mini/footer.permission.tsx", "Tell OpenCode what", "Tell helium what");
await edit("mini/footer.prompt.tsx", "close OpenCode", "close helium");
await edit("component/terminal-pane.tsx", "restart OpenCode", "restart helium");
await edit("feature-plugins/sidebar/footer.tsx", "OpenCode includes free models so you can start immediately.", "helium starts with GPT 6 Luna.");
console.log("Branded as helium", VERSION);
export {};
