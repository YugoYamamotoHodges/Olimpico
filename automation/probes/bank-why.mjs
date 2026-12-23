/* Public-safe: from the latest private bank report, how many answers each recipe lost at each step (counts only, no names). */
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data: list } = await sb.storage.from("reports").list("", { sortBy: { column: "name", order: "desc" }, limit: 30 });
const name = list.find(f => /-bank\.md$/.test(f.name)).name;
const text = await (await sb.storage.from("reports").download(name)).data.text();
console.log("report:", name);
let cur = null;
for (const l of text.split("\n")) {
  const h = l.match(/^## (bank-[a-z0-9-]+):/); if (h) { cur = h[1]; console.log("\n" + cur); continue; }
  if (!cur) continue;
  const dw = l.match(/^\s+dropped (\d+) that Wikidata/); if (dw) { console.log("  dropped " + dw[1] + " (not the right type on Wikidata)"); continue; }
  const m = l.match(/^\s+(Claude listed \d+|\d+ answers · .*|Olímpico: .*|no Olímpico.*)$/);
  if (m) { console.log("  " + m[1].replace(/Olímpico: [^·]+·/, "Olímpico: (hidden) ·")); continue; }
  const d = l.match(/^\s+dropped (\d+): (.*)$/);
  if (d) { const parts = d[2].split("; "); const why = {}; for (const p of parts) { const w = (p.match(/\(([^)]*)\)$/) || [, "?"])[1]; why[w] = (why[w] || 0) + 1; } console.log("  dropped", d[1], JSON.stringify(why)); continue; }
  const s = l.match(/^\s+strict check removed (\d+):/); if (s) console.log("  strict check removed", s[1]);
  const ai = l.match(/^\s+AI (.*)$/); if (ai) console.log("  AI " + ai[1].replace(/"[^"]*"/g, '"…"').replace(/: [^:]*$/, m => m.length > 140 ? m.slice(0, 140) + "…" : m));
  if (/reference page (missing|failed)/.test(l)) console.log("  " + l.trim());
}
