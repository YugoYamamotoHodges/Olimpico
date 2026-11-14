const { createClient } = await import("@supabase/supabase-js");
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data: t } = await sb.from("prompts").select("id,day,slot,status,template,q,hint,params").eq("day", "2026-11-15").order("slot");
console.log(JSON.stringify(t, null, 0));
const { data: b } = await sb.from("prompts").select("*").eq("id", "ballon");
const r = b[0]; console.log("BALLON", JSON.stringify({ ...r, answers: r.answers.slice(0, 4), meta: { ...r.meta, rows: (r.meta?.rows || []).slice(0, 3) } }));
const { data: c } = await sb.from("prompts").select("id,template,params,meta").eq("template", "fun").limit(1);
console.log("FUN", JSON.stringify({ ...c[0], meta: { ...c[0].meta, rows: (c[0].meta?.rows || []).slice(0, 2) } }).slice(0, 1500));
