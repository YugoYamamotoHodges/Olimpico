/* Read-only (Dec 2026): ask Claude which accepted answers on the next days' prompts are certainly wrong. Saves nothing. */
import { createClient } from "@supabase/supabase-js";
import { ask, MODELS, AUDIENCE, spent } from "../ai.mjs";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const from = process.env.FROM || "2026-12-04", to = process.env.TO || "2026-12-10";
const { data } = await sb.from("prompts").select("id,q,hint,answers,day,slot,meta").eq("status", "approved").gte("day", from).lte("day", to).order("day").order("slot");
for (const row of data) {
  const names = row.answers.map(a => a[0]);
  const src = Object.fromEntries(((row.meta && row.meta.rows) || []).map(m => [m.n, m.c || "-"]));
  const j = await ask(MODELS.review, `${AUDIENCE}

Prompt: "${row.q}"${row.hint ? `\nHint shown to players: "${row.hint}"` : ""}

Accepted answers:
${names.map((n, i) => `${i + 1}. ${n}`).join("\n")}

List ONLY the numbers of answers you are certain are WRONG for this exact prompt (every condition and year limit), each with the
reason in a few words. Leave out anything you're not sure about. Do not write out your checking.
Reply with ONLY this JSON object: {"wrong": [[12, "never played for Tottenham's first team"]]}`, 300 + names.length * 4, "audit");
  const wrong = (j && j.wrong || []).filter(w => Array.isArray(w) && names[+w[0] - 1]);
  console.log(`${row.day} #${row.slot} [${row.id}] ${row.q} · ${names.length} answers · star ${(row.answers.find(a => a[1] === 5) || [])[0]}`);
  for (const [n, why] of wrong) console.log(`   ✗ ${names[n - 1]} (source: ${src[names[n - 1]] || "-"}) — ${why}`);
  if (!j) console.log("   (audit reply unreadable)");
}
console.log("spend", JSON.stringify(spent()));
