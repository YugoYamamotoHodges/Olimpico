/* fix: slots are 0–6. Shift the six down one (in order) and add the seventh at 6 */
import { readFileSync } from "node:fs";
const { createClient } = await import("@supabase/supabase-js");
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const DAY = "2026-11-15", rows = JSON.parse(readFileSync("probes/data-1115.json", "utf8")).sort((a, b) => a.slot - b.slot);
for (const r of rows) {
  const slot = r.slot - 1;
  const { error } = r.slot === 7 ? await sb.from("prompts").upsert({ ...r, slot, updated_at: new Date().toISOString() })
    : await sb.from("prompts").update({ slot, updated_at: new Date().toISOString() }).eq("id", r.id);
  console.log("slot", slot, r.q, error ? "ERROR " + error.message : "ok");
}
const { data: now } = await sb.from("prompts").select("id,slot,q,answers").eq("status", "approved").eq("day", DAY).order("slot");
console.log("\n" + DAY + " now:"); for (const p of now) console.log(" ", p.slot, p.q, "·", p.answers.length, "answers · Olímpico", p.answers.filter(a => a[1] === 5).map(a => a[0]).join(""));
const { data: d14 } = await sb.from("prompts").select("slot").eq("status", "approved").eq("day", "2026-11-16").order("slot"); console.log("Nov 16 slots:", d14.map(x => x.slot).join(","));
