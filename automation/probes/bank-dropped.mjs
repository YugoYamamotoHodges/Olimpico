/* Prints the names a bank recipe dropped as "no Wikipedia article" in the latest bank report (for debugging the
   title lookup). Only use for recipes whose answers are public facts (award winners). */
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const want = process.env.RECIPE || "bank-award-golden-boy";
const { data: list } = await sb.storage.from("reports").list("", { sortBy: { column: "name", order: "desc" }, limit: 30 });
const text = await (await sb.storage.from("reports").download(list.find(f => /-bank\.md$/.test(f.name)).name)).data.text();
let on = false;
for (const l of text.split("\n")) {
  if (/^## /.test(l)) on = l.startsWith("## " + want + ":");
  else if (on && /^\s+dropped \d+: /.test(l)) for (const p of l.replace(/^\s+dropped \d+: /, "").split("; ")) if (/no Wikipedia article/.test(p)) console.log(JSON.stringify(p));
}
