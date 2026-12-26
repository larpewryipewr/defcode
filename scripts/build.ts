// HELIUM_BUILD_KEY=... bun run build  — the key ends up inside the binary and can be extracted.
// HELIUM_ENGINE: engine binary to ship (the branded one in release builds). HELIUM_TARGET: e.g. darwin-arm64.
import { chmodSync, copyFileSync } from "node:fs";
import { engineBinary } from "../src/adapters.ts";

const engine = process.env.HELIUM_ENGINE || engineBinary(); // resolved before dist/ exists
const target = process.env.HELIUM_TARGET;
const windows = target ? target.startsWith("windows") : process.platform === "win32";
const result = Bun.spawnSync(["bun", "build", "--compile", ...(target ? [`--target=bun-${target}`] : []), "src/cli.ts",
  "--outfile", "dist/helium", "--define", `HELIUM_EMBEDDED_KEY=${JSON.stringify(process.env.HELIUM_BUILD_KEY ?? "")}`],
  { stdio: ["inherit", "inherit", "inherit"] });
if (result.exitCode === 0) {
  const out = windows ? "dist/helium-engine.exe" : "dist/helium-engine";
  copyFileSync(engine, out);
  chmodSync(out, 0o755);
}
process.exit(result.exitCode);
