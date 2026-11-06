/* read-only: what's on the schedule for the next week */
import { createClient } from "@supabase/supabase-js";
import { etToday } from "../plan.mjs";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("id,q,day,slot,answers,meta->model,meta->auto->built").eq("status", "approved").gt("day", etToday()).order("day").order("slot");
let last = "";
for (const r of data) { if (r.day !== last) { console.log("\n" + r.day); last = r.day; }
  const star = (r.answers || []).filter(a => a[1] === 5).map(a => a[0]).join(" & ");
  const t = [1, 2, 3, 4].map(k => r.answers.filter(a => a[1] === k).length).join("/");
  console.log(`  ${r.slot} ${r.q} · ${r.answers.length} answers (${t}) · ★ ${star}${r.built && r.built > "2026-11-06T23:30" ? "  [NEW]" : ""}`); }
