/* one-off: Inter Miami only exists since 2018, so drop "since 1990" from its scheduled question */
import { createClient } from "@supabase/supabase-js";
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("id,q,hint,params").eq("status", "approved").like("q", "%Inter Miami since 1990%");
for (const r of data) {
  const params = { ...r.params }; delete params.era;
  const { error } = await sb.from("prompts").update({ q: "Name a player who has played for Inter Miami", hint: "Men's first team. Loans count.", params }).eq("id", r.id);
  console.log(r.id, error ? error.message : "updated");
}
