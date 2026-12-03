/* One-off fix (Dec 2026): David Beckham never played for Tottenham's first team: remove him from the Spurs + Real Madrid prompt. */
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const id = "both-q18741-q8682";
const { data: row, error } = await sb.from("prompts").select("*").eq("id", id).single();
if (error) { console.log(error.message); process.exit(1); }
const before = row.answers.length;
row.answers = row.answers.filter(a => a[0] !== "David Beckham");
if (row.meta && row.meta.rows) row.meta.rows = row.meta.rows.filter(m => m.n !== "David Beckham");
row.updated_at = new Date().toISOString();
const { error: e2 } = await sb.from("prompts").upsert(row);
console.log(row.day, row.q, `answers ${before} -> ${row.answers.length}`, e2 ? "ERROR " + e2.message : "saved", "· star", (row.answers.find(a => a[1] === 5) || [])[0]);
console.log(row.answers.map(a => a[0]).join(", "));
