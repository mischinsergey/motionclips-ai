// Растеризация SVG-логотипа в PNG через Chromium (Remotion renderStill).
// Использование: node scripts/render-logo.mjs out.png --props props.json
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");

const outPath = process.argv[2];
const propsFlag = process.argv.indexOf("--props");
const propsArg = propsFlag !== -1 ? process.argv[propsFlag + 1] : null;
const inputProps = propsArg ? JSON.parse(fs.readFileSync(propsArg, "utf8").replace(/^\uFEFF/, "")) : {};

const bundleDir = path.join(root, ".bundle");
const entryMarker = path.join(bundleDir, "index.html");
const newestSrc = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true }).reduce((latest, entry) => {
    const full = path.join(dir, entry.name);
    const stamp = entry.isDirectory() ? newestSrc(full) : fs.statSync(full).mtimeMs;
    return Math.max(latest, stamp);
  }, 0);
const needsBundle =
  !fs.existsSync(entryMarker) || newestSrc(path.join(root, "src")) > fs.statSync(entryMarker).mtimeMs;
const serveUrl = needsBundle
  ? await bundle({ entryPoint: path.join(root, "src", "index.ts"), outDir: bundleDir })
  : bundleDir;

const composition = await selectComposition({ serveUrl, id: "LogoStill", inputProps });
await renderStill({
  serveUrl,
  composition,
  output: outPath,
  inputProps,
  imageFormat: "png",
});
console.log(JSON.stringify({ ok: true, outPath }));
