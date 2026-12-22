// Bundle the real TypeScript modules without loading Vite's local environment.
import { build } from "esbuild";
import { mkdir, writeFile } from "node:fs/promises";

const outdir = "../.howl/frontend";
const target = process.argv[2];
const browser = target === "browser";
if (!["browser", "unit", "parity"].includes(target)) throw new Error("Unknown test target");
await mkdir(outdir, { recursive: true });
const result = await build({
  entryPoints: [browser ? "tests/browser.tsx" : "tests/" + target + ".mjs"],
  bundle: true,
  platform: browser ? "browser" : "node",
  target: browser ? "es2022" : "node22",
  write: !browser,
  outdir,
  outExtension: { ".js": ".cjs" },
  loader: { ".svg": "dataurl" },
  define: {
    "import.meta.env.VITE_API_URL": JSON.stringify("/api"),
    "process.env.NODE_ENV": JSON.stringify("production"),
  },
});

if (browser) {
  const script = result.outputFiles.find((f) => f.path.endsWith(".cjs")).text;
  const css = result.outputFiles.find((f) => f.path.endsWith(".css")).text;
  // A single portable file makes the same test available on offline devices.
  await writeFile(
    outdir + "/browser.html",
    `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="connect-src 'none'">
<title>HOWL local check</title><style>${css}</style></head>
<body><div id="root"></div><output id="result">Running</output>
<script>${script.replace(/<\/script/gi, "<\\/script")}</script></body></html>`,
  );
}
