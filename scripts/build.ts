// HELIUM_BUILD_KEY=... bun run build  — the key ends up inside the binary and can be extracted.
import { chmodSync, copyFileSync } from "node:fs";
import { engineBinary } from "../src/adapters.ts";

const engine = engineBinary(); // resolved before dist/ exists
const key = process.env.HELIUM_BUILD_KEY ?? "";
const result = Bun.spawnSync(["bun", "build", "--compile", "src/cli.ts", "--outfile", "dist/helium",
  "--define", `HELIUM_EMBEDDED_KEY=${JSON.stringify(key)}`], { stdio: ["inherit", "inherit", "inherit"] });
if (result.exitCode === 0) {
  const target = process.platform === "win32" ? "dist/helium-engine.exe" : "dist/helium-engine";
  copyFileSync(engine, target);
  chmodSync(target, 0o755);
}
process.exit(result.exitCode);
