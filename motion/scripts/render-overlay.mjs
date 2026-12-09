// Рендер графического слоя в ProRes 4444 с alpha-каналом.
// Использование: node scripts/render-overlay.mjs out.mov --props props.json
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");

const outPath = process.argv[2] ?? path.join(root, "out", "overlay.mov");
const propsFlag = process.argv.indexOf("--props");
const propsArg = propsFlag !== -1 ? process.argv[propsFlag + 1] : process.argv[3];
const inputProps = !propsArg
  ? {}
  : propsArg.endsWith(".json")
    ? JSON.parse(fs.readFileSync(propsArg, "utf8").replace(/^\uFEFF/, ""))
    : JSON.parse(propsArg);

// Бандл пересобирается только при изменении исходников: сборка Chromium-страницы дорогая.
const bundleDir = path.join(root, ".bundle");
const entryMarker = path.join(bundleDir, "index.html");
const srcMarker = path.join(root, "src");
// Каталог src не меняет mtime при правке файлов внутри: смотрим самый свежий файл.
const newestSrc = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true }).reduce((latest, entry) => {
    const full = path.join(dir, entry.name);
    const stamp = entry.isDirectory() ? newestSrc(full) : fs.statSync(full).mtimeMs;
    return Math.max(latest, stamp);
  }, 0);
const needsBundle =
  !fs.existsSync(entryMarker) ||
  newestSrc(srcMarker) > fs.statSync(entryMarker).mtimeMs;
const serveUrl = needsBundle
  ? await bundle({ entryPoint: path.join(root, "src", "index.ts"), outDir: bundleDir })
  : bundleDir;
const composition = await selectComposition({
  serveUrl,
  id: "ClipOverlay",
  inputProps,
});

await renderMedia({
  serveUrl,
  composition,
  codec: "prores",
  proResProfile: "4444",
  pixelFormat: "yuva444p10le",
  imageFormat: "png",
  outputLocation: outPath,
  inputProps,
  chromiumOptions: { gl: "swangle" },
});

console.log(JSON.stringify({ ok: true, outPath, frames: composition.durationInFrames }));
