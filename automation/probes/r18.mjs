/* time-sensitive swap: tomorrow's "midfielder for Scotland since 1990" out, the easy EA FC Icons prompt (planned for Nov 15) in */
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data: a } = await sb.from("prompts").select("id,q,day,slot,meta").eq("status", "approved").eq("day", "2026-11-10").like("q", "%Scotland%");
const { data: b } = await sb.from("prompts").select("id,q,day,slot").eq("status", "approved").eq("id", "fun-icons");
console.log("found:", JSON.stringify(a.map(x => [x.id, x.q, x.slot])), JSON.stringify(b));
if (a.length === 1 && b.length === 1) {
  const s = a[0], i = b[0];
  const meta = { ...s.meta, auto: { ...(s.meta.auto || {}), swapped: "too hard for the audience" } }; delete meta.plan;
  let r = await sb.from("prompts").update({ status: "cut", day: null, slot: null, meta, updated_at: new Date().toISOString() }).eq("id", s.id); console.log("cut scotland:", r.error ? r.error.message : "ok");
  r = await sb.from("prompts").update({ day: "2026-11-10", slot: s.slot, updated_at: new Date().toISOString() }).eq("id", i.id); console.log("icons to Nov 10:", r.error ? r.error.message : "ok");
}
