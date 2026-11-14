/* put the 7 conference-final prompts on 2026-11-15 (replacing the autopilot's 7), then read back */
import { readFileSync } from "node:fs";
const { createClient } = await import("@supabase/supabase-js");
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const DAY = "2026-11-15", rows = JSON.parse(readFileSync("probes/data-1115.json", "utf8"));
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
if (today >= DAY) throw new Error("too late: it's already " + today);
if (rows.length !== 7 || new Set(rows.map(r => r.slot)).size !== 7) throw new Error("need 7 prompts in 7 slots");
const { data: old } = await sb.from("prompts").select("id,slot,q,meta").eq("status", "approved").eq("day", DAY);
const ours = new Set(rows.map(r => r.id));
for (const o of old.filter(o => !ours.has(o.id))) {
  const meta = { ...(o.meta || {}), unscheduled: "replaced by the conference-final prompts on " + DAY };
  delete meta.plan;
  const { error } = await sb.from("prompts").update({ status: "draft", day: null, slot: null, meta, updated_at: new Date().toISOString() }).eq("id", o.id);
  console.log("off the schedule:", o.slot, o.q, error ? "ERROR " + error.message : "ok");
}
for (const r of rows) {
  const { error } = await sb.from("prompts").upsert({ ...r, updated_at: new Date().toISOString() });
  console.log("on", DAY, "slot", r.slot, r.q, r.answers.length, "answers", error ? "ERROR " + error.message : "ok");
}
const { data: now } = await sb.from("prompts").select("id,slot,q,answers").eq("status", "approved").eq("day", DAY).order("slot");
console.log("\n" + DAY + " now:"); for (const p of now) console.log(" ", p.slot, p.q, "·", p.answers.length, "answers · Olímpico", p.answers.filter(a => a[1] === 5).map(a => a[0]).join(""));
