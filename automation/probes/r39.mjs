/* fix: a starred answer's own tier was stored as 5, so unstarring in the Studio kept it an Olímpico */
const { createClient } = await import("@supabase/supabase-js");
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const { data } = await sb.from("prompts").select("*").like("id", "custom-1115-%");
for (const p of data) {
  const meta = p.meta || {}; let fixed = [];
  for (const r of meta.rows || []) if (r.t === 5) { r.t = 4; fixed.push(r.n); }
  /* FDU: Spencer King comes off Olímpico, Noah Belo (the user's pick) stays */
  if (p.id === "custom-1115-fdu") {
    p.answers = p.answers.map(a => a[0] === "Spencer King" ? [a[0], 4, ...a.slice(2)] : a);
    for (const r of meta.rows) if (r.n === "Spencer King") { r.s = false; r.t = 4; }
  }
  const { error } = await sb.from("prompts").update({ answers: p.answers, meta, updated_at: new Date().toISOString() }).eq("id", p.id);
  console.log(p.slot, p.q, "· hidden tier fixed for:", fixed.join(", ") || "-", "· Olímpico now:", p.answers.filter(a => a[1] === 5).map(a => a[0]).join(", "), error ? "ERROR " + error.message : "ok");
}
