// Рендер графического слоя в прозрачный WebM (VP9 + alpha).
// Использование: node scripts/render-overlay.mjs <out.webm> '<json props>'
import path from "node:path";
import { fileURLToPath } from "node:url";

import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");

const outPath = process.argv[2] ?? path.join(root, "out", "overlay.webm");
const propsJson = process.argv[3] ?? "{}";
const inputProps = JSON.parse(propsJson);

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
