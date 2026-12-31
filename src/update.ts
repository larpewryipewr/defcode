import { basename, dirname, join } from "node:path";
import { chmodSync, mkdtempSync, renameSync, rmSync, lstatSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { VERSION } from "./config.ts";

const repo = "larpewryipewr/defcode";
export function newer(tag: string, version: string) {
  if (!/^v?\d+\.\d+(\.\d+)?$/.test(tag)) return false;
  return Bun.semver.order(tag.replace(/^v/,"").split(".").concat(["0"]).slice(0,3).join("."),
    version.split(" ")[0]!.split(".").concat(["0"]).slice(0,3).join(".")) > 0;
}
async function download(url: string) {
  const response = await fetch(url,{headers:{"User-Agent":"Helium-Code-Updater"}});
  if (!response.ok) throw Error("GitHub HTTP " + response.status);
  return response;
}
export async function update(check:boolean) {
  const release = await (await download("https://api.github.com/repos/"+repo+"/releases/latest")).json() as
    {tag_name:string; draft:boolean; prerelease:boolean; assets:{name:string;digest?:string}[]};
  const tag = release.tag_name;
  if (release.draft || release.prerelease || !newer(tag,VERSION)) {
    console.log("Нет обновлений. Helium "+VERSION+" · GitHub "+tag);
    return 0;
  }
  const win = process.platform === "win32";
  const suffix = "-"+(win?"windows":process.platform)+"-"+process.arch+(win?".zip":".tar.gz");
  const asset = release.assets.find(a=>/^helium-\d+\.\d+(\.\d+)?-/.test(a.name) && a.name.endsWith(suffix) && /^[\w.-]+$/.test(a.name));
  if (!asset) throw Error("Нет сборки для "+suffix);
  console.log("Helium "+tag+" · "+asset.name);
  if (check) return 0;
  const exe = win?"helium.exe":"helium";
  if (basename(process.execPath).toLowerCase()!==exe) throw Error("Используйте установленную сборку Helium.");
  const base = "https://github.com/"+repo+"/releases/download/"+tag+"/";
  const sums = await (await download(base+"SHA256SUMS.txt")).text();
  const hash = sums.split(/\r?\n/).map(line=>line.split(/\s+/)).find(row=>row[1]===asset.name)?.[0];
  const data = await (await download(base+asset.name)).arrayBuffer();
  const actual = new Bun.CryptoHasher("sha256").update(data).digest("hex");
  if (hash!==actual || (asset.digest && asset.digest!=="sha256:"+actual)) throw Error("Ошибка SHA-256");
  const dir = dirname(process.execPath);
  const tmp = mkdtempSync(join(dir,".helium-"));
  const names = [win?"helium-engine.exe":"helium-engine",exe];
  const moved:string[] = [];
  let keep = false;
  try {
    const path = join(tmp,"archive");
    await Bun.write(path,data);
    const tar = win ? join(process.env.SystemRoot || "C:\\Windows","System32","tar.exe") : "/usr/bin/tar";
    execFileSync(tar,["-xf",path,"-C",tmp,...names]);
    for (const n of names) {
      if (!lstatSync(join(tmp,n)).isFile()) throw Error("Invalid archive");
      chmodSync(join(tmp,n),0o755);
    }
    for (const n of names) {
      renameSync(join(dir,n),join(tmp,n+".old"));
      moved.push(n);
      renameSync(join(tmp,n),join(dir,n));
    }
    console.log("Установлен Helium "+tag+". Запустите helium заново.");
  } catch (error) {
    keep = true;
    for (const n of moved.reverse()) renameSync(join(tmp,n+".old"),join(dir,n));
    keep = false;
    throw error;
  } finally {
    if (!keep) {
      rmSync(join(tmp,"archive"),{force:true});
      try { rmSync(tmp,{recursive:true,force:true}); } catch { console.warn("После выхода удалите резервную копию "+tmp); }
    }
  }
  return 0;
}
