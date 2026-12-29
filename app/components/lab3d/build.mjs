// Bundles the 3D Lab into dist/, which is committed so the app needs no Node to run.  npm ci && npm run build
import { build } from "esbuild"; import { cpSync, mkdirSync } from "node:fs";
await build({ entryPoints: ["src/main.js"], bundle: true, minify: true, format: "iife", target: "es2020", outfile: "dist/lab.js", legalComments: "eof", supported: { "const-and-let": true } });
mkdirSync("dist/fonts", { recursive: true }); for (const f of ["index.html", "lab.css"]) cpSync(`src/${f}`, `dist/${f}`);
cpSync("src/fonts", "dist/fonts", { recursive: true });
for (const w of ["Regular", "SemiBold", "Bold"]) cpSync(`../../static/TitilliumWeb-${w}.ttf`, `dist/fonts/TitilliumWeb-${w}.ttf`);
