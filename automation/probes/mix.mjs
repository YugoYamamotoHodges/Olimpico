/* Public-safe: how many bank vs template prompts each upcoming day has (counts only). */
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data, error } = await sb.from("prompts").select("day,id,meta").eq("status", "approved").gte("day", "2026-12-24").order("day");
if (error) throw error;
const by = {};
for (const r of data) { const a = (r.meta && r.meta.auto) || {}; const d = by[r.day] ||= { bank: 0, other: 0, themes: new Set(), fam: {}, star: 0 };
  if (String(r.id).startsWith("bank-") || a.family === "bank") { d.bank++; d.themes.add(a.theme || r.id); } else { d.other++; const f = a.family || "manual"; d.fam[f] = (d.fam[f] || 0) + 1; } }
for (const [d, v] of Object.entries(by)) console.log(`${d} · bank ${v.bank} (${v.themes.size} themes) · templates ${v.other} ${JSON.stringify(v.fam)}`);
