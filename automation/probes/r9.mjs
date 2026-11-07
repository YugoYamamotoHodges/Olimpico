/* read-only: dump scheduled club / national-team prompts (answers + Wikidata ids) for comparison with the reference database */
import fs from "node:fs";
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("id,q,day,template,params,answers,meta").eq("status", "approved").gte("day", "2026-11-07").in("template", ["club_players", "nation_position", "two_clubs"]);
fs.writeFileSync("probes/out/scheduled.json", JSON.stringify(data.map(r => ({ id: r.id, q: r.q, day: r.day, template: r.template, params: r.params, rows: (r.meta.rows || []).map(x => [x.n, x.q, x.c]) }))));
console.log(data.length, "prompts");
