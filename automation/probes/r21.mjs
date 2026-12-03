/* Read-only (Dec 2026): replay what the game page picks for recent days, using the page's own code and public key. */
import { readFileSync } from "node:fs";
import { createClient } from "@supabase/supabase-js";

const html = readFileSync(new URL("../../index.html", import.meta.url), "utf8");
const grab = (start, end) => { const i = html.indexOf(start); return html.slice(i, html.indexOf(end, i)); };
const pub = html.match(/SB_KEY = "([^"]+)"/)[1];
const code = [
  "const LAUNCH = Date.UTC(2026, 10, 2);",
  grab("const keyToUTC", "function hash"),
  grab("const ORDER = [", "/* Practice only"),
  "return { ORDER, REMOTE_DAYS, setPool: p => POOL = p, dayPicks, builtinFor, puzzleNo };"
].join("\n");
const api = new Function("let POOL = [];\n" + code)();

const sbPub = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", pub, { auth: { persistSession: false } });
for (const KEY of ["2026-11-28", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]) {
  for (const k of Object.keys(api.REMOTE_DAYS)) delete api.REMOTE_DAYS[k];
  const t = Date.now();
  const { data, error } = await sbPub.from("prompts").select("id,q,hint,answers,day,slot").eq("status", "approved").lte("day", KEY).order("day").order("slot");
  const ms = Date.now() - t;
  if (error) { console.log(KEY, "query error", error.message); continue; }
  const POOL = [];
  for (const r of data) { if (!Array.isArray(r.answers) || !r.answers.length) continue; POOL.push({ id: r.id, q: r.q }); (api.REMOTE_DAYS[r.day] ||= []).push(r.id); }
  api.setPool(POOL);
  const picks = api.dayPicks(KEY);
  const missingOrder = api.ORDER.filter(id => !POOL.some(p => p.id === id));
  console.log(`${KEY} puzzle #${api.puzzleNo(KEY)} · query ${ms} ms, ${data.length} rows, ${JSON.stringify(data).length} bytes · picks ${picks.length}/7 · ORDER ${api.ORDER.length} ids, ${missingOrder.length} not in database`);
  console.log("   ", picks.map(i => POOL[i].q.slice(0, 60)).join(" | "));
}

const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
console.log("== plays by time (UTC) around Dec 1 ==");
const { data: pl, error: e } = await sb.from("plays").select("day,prompt_id,created_at").gte("created_at", "2026-11-30T00:00:00Z").lte("created_at", "2026-12-02T12:00:00Z").order("created_at").limit(5000);
if (e) console.log(e.message);
else { const by = {}; for (const r of pl) { const k = r.created_at.slice(0, 13) + "h day=" + r.day; by[k] = (by[k] || 0) + 1; } for (const [k, v] of Object.entries(by)) console.log(k, v); }
