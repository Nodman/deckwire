// Renders the Mac card (src/card.tsx) in a few states into one HTML page, outside Steam:
//   node tests/ui/harness/render.mjs OUT.html   (then open it, or screenshot it headless)
// A tiny h() stands in for React; Steam's CSS variables are absent, so the fallbacks show.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.join(here, "..", "..", "..", "src");
const out = process.argv[2] ?? path.join(here, "card.html");

function classic(file) {
    const code = ts.transpileModule(fs.readFileSync(path.join(src, file), "utf8"), {
        compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.ESNext,
                           jsx: ts.JsxEmit.React, jsxFactory: "h", jsxFragmentFactory: "Fragment" },
    }).outputText;
    return code.replace(/^import .*$/gm, "").replace(/^export /gm, "");
}

const h = `
const Fragment = (p) => p.children;
function h(type, props, ...children) {
  props = props || {};
  if (typeof type === "function") return type({ ...props, children });
  const svg = ["svg", "rect", "path"].includes(type);
  const el = svg ? document.createElementNS("http://www.w3.org/2000/svg", type) : document.createElement(type);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "style") for (const [sk, sv] of Object.entries(v)) el.style[sk] = sv;
    else el.setAttribute(k === "strokeWidth" ? "stroke-width" : k === "strokeLinejoin" ? "stroke-linejoin" : k, v);
  }
  for (const c of children.flat(Infinity)) if (c != null && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}`;

const bat = (pct, charging, on_ac, minutes_left = null) => ({ pct, charging, on_ac, minutes_left });
const lid = (state, reason = null) => ({ setting: true, state, reason });
const scenes = [
    ["Playing on battery, lid closed", { ok: true, battery: bat(72, false, false, 145), cpu_pct: 38, gpu_pct: 81, thermal: "fair", chip_c: 71, lid_awake: lid("on") }, { rx_mbps: 585, tx_mbps: 3.2, max_mbps: 10000 }],
    ["Charging, idle", { ok: true, battery: bat(54, true, true), cpu_pct: 6, gpu_pct: 3, thermal: "nominal", chip_c: 44, lid_awake: lid("off") }, { rx_mbps: 0.4, tx_mbps: 0.1, max_mbps: 10000 }],
    ["Low battery, hot", { ok: true, battery: bat(24, false, false, 38), cpu_pct: 93, gpu_pct: 97, thermal: "serious", chip_c: 96, lid_awake: lid("stopping", "battery 19%, floor 20%") }, { rx_mbps: 598, tx_mbps: 4, max_mbps: 10000 }],
    ["Critical, USB 2 cable", { ok: true, battery: bat(8, false, false, 9), cpu_pct: 55, gpu_pct: 72, thermal: "critical", chip_c: 101, lid_awake: lid("refused", "on battery below 20%") }, { rx_mbps: 402, tx_mbps: 2, max_mbps: 480 }],
    ["Full, on power, values missing", { ok: true, battery: bat(100, false, true), cpu_pct: null, gpu_pct: 12, thermal: null, chip_c: null }, { rx_mbps: null, tx_mbps: null, max_mbps: 10000 }],
];

const html = `<!doctype html><meta charset="utf-8"><title>Mac card</title>
<style>body{margin:0;padding:16px;background:#0e141b;font-family:"Motiva Sans",Arial,sans-serif;color:#dcdedf;display:flex;flex-wrap:wrap;gap:20px}
.col{width:${process.env.CARD_WIDTH ?? 300}px}.cap{font-size:11px;color:#8b929a;margin:0 0 4px}
.panel{background:#23262e;padding:8px 12px;border-radius:2px}</style>
<script>${h}\n${classic("levels.ts")}\n${classic("card.tsx")}
const scenes = ${JSON.stringify(scenes)};
addEventListener("DOMContentLoaded", () => {
  for (const [name, mac, link] of scenes) {
    const col = h("div", { class: "col" }, h("p", { class: "cap" }, name),
      h("div", { class: "panel" }, h(MacCard, { mac, link })));
    document.body.append(col);
  }
  document.body.append(h("div", { class: "col" }, h("p", { class: "cap" }, "Status not available"),
    h("div", { class: "panel" }, h(QuietLine, { text: "Mac status not available: the host is not running or too old" }))));
});
</script>`;
fs.writeFileSync(out, html);
console.log(out);
