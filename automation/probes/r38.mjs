const { createClient } = await import("@supabase/supabase-js");
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("*").eq("id", "custom-1115-fdu");
const p = data[0];
console.log("updated_at", p.updated_at, "status", p.status, "day", p.day, "slot", p.slot, "template", p.template, "params", JSON.stringify(p.params));
console.log("answers", p.answers.length, "stars:", p.answers.filter(a => a[1] === 5).map(a => a[0]));
console.log("Spencer in answers:", JSON.stringify(p.answers.find(a => /Spencer/.test(a[0]))));
console.log("meta keys", Object.keys(p.meta || {}), "meta rows", (p.meta.rows || []).length, "Spencer meta:", JSON.stringify((p.meta.rows || []).find(r => /Spencer/.test(r.n))));
console.log("meta stars:", (p.meta.rows || []).filter(r => r.s || r.t === 5).map(r => r.n));
