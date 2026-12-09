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
    ? JSON.parse(fs.readFileSync(propsArg, "utf8"))
    : JSON.parse(propsArg);

const serveUrl = await bundle({ entryPoint: path.join(root, "src", "index.ts") });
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
