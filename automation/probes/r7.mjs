/* read-only: find duplicate answers in scheduled prompts */
import { createClient } from "@supabase/supabase-js";
import { norm } from "../engine.mjs";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("id,q,day,answers,meta").eq("status", "approved").gte("day", "2026-11-06").order("day");
for (const r of data) {
  const byName = new Map(), byKey = new Map(), byQ = new Map();
  for (const [n, t, ...al] of r.answers) { byName.set(n, (byName.get(n) || 0) + 1); for (const k of [n, ...al]) { const key = norm(k); (byKey.get(key) || byKey.set(key, new Set()).get(key)).add(n); } }
  for (const m of (r.meta && r.meta.rows) || []) if (m.q) { (byQ.get(m.q) || byQ.set(m.q, []).get(m.q)).push(m.n); }
  const sameName = [...byName].filter(([, c]) => c > 1).map(([n, c]) => `${n}×${c}`);
  const sameQ = [...byQ].filter(([, l]) => l.length > 1).map(([q, l]) => `${q}:${l.join("|")}`);
  const sharedKey = [...byKey].filter(([, s]) => s.size > 1).map(([k, s]) => `"${k}"→${[...s].join("|")}`);
  console.log(`${r.day} ${r.q} · ${r.answers.length} answers, ${(r.meta && r.meta.rows || []).length} meta rows · same name: ${sameName.length} · same qid: ${sameQ.length} · shared spelling: ${sharedKey.length}`);
  if (sameName.length) console.log("   names: " + sameName.slice(0, 12).join(", "));
  if (sameQ.length) console.log("   qids: " + sameQ.slice(0, 6).join(", "));
  if (sharedKey.length) console.log("   spellings: " + sharedKey.slice(0, 6).join(", "));
}
