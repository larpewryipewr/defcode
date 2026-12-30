import { credit } from "./credit.ts";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { HeliumConfig } from "./config.ts";

const LANGUAGE = { ru: "Russian", en: "English", de: "German", es: "Spanish", fr: "French", zh: "Chinese" };
// accent: [dark accent, dark selected, light accent, light selected]
const ACCENTS = {
  teal: ["#7fd3d3", "#314b4a", "#00696b", "#cce8e7"],
  blue: ["#9ecaff", "#33445c", "#0061a4", "#d6e3ff"],
  violet: ["#d3bcfd", "#443a57", "#65558f", "#e9ddff"],
} as const;

/** Terminal theme with the same colours as the desktop and Android UI. */
export function theme(accent: keyof typeof ACCENTS) {
  const [dark, darkSel, light, lightSel] = ACCENTS[accent];
  const pair = (d: string, l: string) => ({ dark: d, light: l });
  const main = pair(dark, light), text = pair("#dde4e3", "#161d1d"), muted = pair("#bec9c8", "#3f4949");
  const red = pair("#ffb4ab", "#ba1a1a"), green = pair("#8bd69a", "#1b6d32"), yellow = pair("#e8c46c", "#7a5900");
  const bg = pair("#0e1414", "#f4fbfa"), panel = pair("#1a2020", "#e9f1f0"), add = pair("#1f4329", "#cdeed0"), del = pair("#4a2423", "#ffdad6");
  return {
    $schema: "https://opencode.ai/theme.json",
    theme: {
      primary: main, secondary: main, accent: main, info: main, error: red, warning: yellow, success: green,
      text, textMuted: muted, background: bg, backgroundPanel: panel, backgroundElement: pair("#242a2a", "#dee8e7"),
      border: pair("#3f4949", "#bec9c8"), borderActive: main, borderSubtle: pair(darkSel, lightSel),
      diffAdded: green, diffRemoved: red, diffContext: muted, diffHunkHeader: muted, diffHighlightAdded: green, diffHighlightRemoved: red,
      diffAddedBg: add, diffRemovedBg: del, diffContextBg: panel, diffLineNumber: muted, diffAddedLineNumberBg: add, diffRemovedLineNumberBg: del,
      markdownText: text, markdownHeading: main, markdownLink: main, markdownLinkText: main, markdownCode: green, markdownBlockQuote: muted,
      markdownEmph: yellow, markdownStrong: text, markdownHorizontalRule: muted, markdownListItem: main, markdownListEnumeration: main,
      markdownImage: main, markdownImageText: main, markdownCodeBlock: text,
      syntaxComment: muted, syntaxKeyword: main, syntaxFunction: yellow, syntaxVariable: text, syntaxString: green,
      syntaxNumber: yellow, syntaxType: main, syntaxOperator: muted, syntaxPunctuation: text,
    },
  };
}

export function writeEngineFiles(directory: string, config: HeliumConfig): void {
  mkdirSync(join(directory, "themes"), { recursive: true });
  for (const name of Object.keys(ACCENTS) as (keyof typeof ACCENTS)[])
    writeFileSync(join(directory, "themes", `helium-${name}.json`), JSON.stringify(theme(name)));
  const path = join(directory, "cli.json");
  let current: Record<string, unknown> = {};
  try { if (existsSync(path)) current = JSON.parse(readFileSync(path, "utf8")); } catch { /* rewritten below */ }
  writeFileSync(path, JSON.stringify({ ...current, theme: { name: `helium-${config.accent}`, mode: config.theme } }, null, 2));
  const attribution = config.coAuthor ? "When the user asks you to create a Git commit, append this trailer once after a blank line: " + credit(config.coEmail) : "";
  writeFileSync(join(directory, "AGENTS.md"), `You are Helium Code. Always answer in ${LANGUAGE[config.language]}.\n${attribution}\n`);
}
