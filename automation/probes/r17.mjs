/* the father prompt end to end with Claude (review + Wikipedia check + rarity) */
const { allIdeas } = await import("../catalog.mjs");
const { buildIdea } = await import("../buildidea.mjs");
const { toDbRow, pickOlimpico } = await import("../engine.mjs");
const { spent } = await import("../ai.mjs");
for (const key of ["fun:father"]) {
  const idea = allIdeas().find(i => i.key === key); const s = await idea.make();
  const r = await buildIdea(s, console.log);
  if (!r.ok) { console.log("✗", r.reason); continue; }
  const row = toDbRow({ id: s.id, q: s.q, rows: r.answers, people: true, template: s.tpl, params: s.params });
  console.log(`✓ "${s.q}" · ${r.answers.length} answers · ★ ${pickOlimpico(row)}`);
  console.log("added by Claude:", r.answers.filter(a => a.c === "ai").map(a => a.name).join(", "));
  console.log("flagged by Claude:", r.answers.filter(a => a.aiFlag).map(a => a.name).join(", "));
  console.log("top by AI share:", r.answers.slice().sort((a, b) => (b.l || 0) - (a.l || 0)).slice(0, 12).map(a => `${a.name} ${a.l}`).join(", "));
}
console.log("spent:", JSON.stringify(spent()));
