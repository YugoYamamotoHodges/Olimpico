/* Read-only (Dec 2026): run the Olímpico check on tomorrow's scheduled prompts and print the verdicts. Saves nothing. */
import { createClient } from "@supabase/supabase-js";
import { starCandidates } from "../engine.mjs";
import { verifyAnswers, spent } from "../ai.mjs";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("*").eq("status", "approved").gte("day", "2026-12-04").lte("day", "2026-12-05").order("day").order("slot");
for (const row of data) {
  const cur = (row.answers.find(a => a[1] === 5) || [])[0];
  const cands = starCandidates(row);
  const v = await verifyAnswers(row.q, row.hint, cands);
  console.log(`${row.day} ${row.q}\n   current star: ${cur}\n   ` + (v ? cands.map(n => `${n}: ${v.get(n)}`).join(" · ") : "verify returned null"));
}
console.log("spend", JSON.stringify(spent()));
