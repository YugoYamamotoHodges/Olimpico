/* Read-only check (Dec 2026): what's scheduled per day, recent plays, and whether the fixed manager query now works. */
import { createClient } from "@supabase/supabase-js";
import { buildRows } from "../engine.mjs";
import { allIdeas } from "../catalog.mjs";

const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });

console.log("== approved prompts per day ==");
const { data: pr, error: e1 } = await sb.from("prompts").select("id,day,slot,status,answers").gte("day", "2026-11-15").lte("day", "2026-12-20").order("day").order("slot");
if (e1) console.log("prompts error", e1.message);
const byDay = {};
for (const r of pr || []) { const d = byDay[r.day] ||= { approved: 0, other: 0, empty: 0, slots: [] }; if (r.status === "approved") { d.approved++; d.slots.push(r.slot); if (!Array.isArray(r.answers) || !r.answers.length) d.empty++; } else d.other++; }
for (const [d, v] of Object.entries(byDay)) console.log(d, "approved", v.approved, "other", v.other, "emptyAnswers", v.empty, "slots", v.slots.join(","));

const { data: dr, error: e2 } = await sb.from("prompts").select("id,status,meta").eq("status", "draft").limit(1000);
console.log("drafts:", e2 ? e2.message : (dr || []).length);

console.log("== total approved prompts and payload size (what every visitor downloads) ==");
const { data: all, error: e3 } = await sb.from("prompts").select("id,q,hint,answers,day,slot").eq("status", "approved").lte("day", "2026-12-04");
if (e3) console.log("all error", e3.message); else console.log("rows", all.length, "bytes", JSON.stringify(all).length);

console.log("== plays per day ==");
for (let i = 14; i >= 0; i--) {
  const d = new Date(Date.UTC(2026, 11, 4) - i * 864e5).toISOString().slice(0, 10);
  const { count, error } = await sb.from("plays").select("*", { count: "exact", head: true }).eq("day", d);
  console.log(d, error ? error.message : count);
}

console.log("== manager query (fixed) ==");
const mgr = allIdeas().filter(i => i.family === "manager").slice(0, 4);
for (const i of mgr) {
  const t = Date.now();
  try { const s = await i.make(); const rows = await buildRows(s.cond, [], { views: false }); console.log(i.key, s.q, "->", rows.length, "rows in", Math.round((Date.now() - t) / 1000), "s · e.g.", rows.slice(0, 5).map(r => r.name).join(", ")); }
  catch (e) { console.log(i.key, "FAILED in", Math.round((Date.now() - t) / 1000), "s:", e.message); }
}
