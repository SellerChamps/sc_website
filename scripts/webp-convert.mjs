#!/usr/bin/env node
// Converts every PNG/JPEG under assets/images to a same-name .webp twin
// before `jekyll build`. CI installs sharp on the fly with
// `npm install --no-save sharp` (see .github/workflows/jekyll.yml) and
// _plugins/webp_images.rb rewrites <img> tags to serve the twins.
// Idempotent: twins that already exist are left untouched.

import { readdirSync, statSync, existsSync } from "node:fs";
import path from "node:path";

const ROOT = "assets/images";
const LEGACY = /\.(png|jpe?g)$/i;

let sharp;
try {
  sharp = (await import("sharp")).default;
} catch {
  console.error("sharp is missing: run `npm install --no-save sharp` first.");
  process.exit(1);
}

function walk(dir, out) {
  for (const name of readdirSync(dir)) {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (LEGACY.test(name)) out.push(full);
  }
}

const files = [];
walk(ROOT, files);

let converted = 0;
let existing = 0;
let failed = 0;

for (const file of files) {
  const twin = file.replace(LEGACY, ".webp");
  if (existsSync(twin)) {
    existing++;
    continue;
  }
  const isPng = file.toLowerCase().endsWith(".png");
  try {
    await sharp(file)
      .webp({ quality: isPng ? 82 : 80, effort: 4 })
      .toFile(twin);
    converted++;
  } catch (err) {
    failed++;
    console.error(`Failed to convert ${file}: ${err.message}`);
  }
}

console.log(`webp-convert: ${converted} converted, ${existing} twins already existed, ${failed} failed, ${files.length} scanned.`);
