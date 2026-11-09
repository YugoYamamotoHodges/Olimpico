const { allIdeas } = await import("../catalog.mjs");
const { buildIdea } = await import("../buildidea.mjs");
const { toDbRow, pickOlimpico } = await import("../engine.mjs");
for (const key of ["fun:father", "fun:brother", "fun:tall", "trophy:Q483794"]) {
  const idea = allIdeas().find(i => i.key === key);
  for (let t = 0; t < 2; t++) try {
    const s = await idea.make(); const r = await buildIdea(s, () => {});
    if (!r.ok) { console.log(`✗ ${key}: ${r.reason}`); break; }
    const row = toDbRow({ id: s.id, q: s.q, rows: r.answers, people: s.people !== false, template: s.tpl, params: s.params });
    console.log(`✓ ${key} "${s.q}" · ${r.answers.length} answers · known ${r.diff.known} · ★ ${pickOlimpico(row)}`);
    const names = r.answers.map(a => a.name);
    console.log("    has Haaland/Weah/Wright-Phillips/Schmeichel/Chiesa:", ["Erling Haaland", "Timothy Weah", "Shaun Wright-Phillips", "Kasper Schmeichel", "Federico Chiesa"].map(n => `${n.split(" ").pop()} ${names.includes(n) ? "yes" : "no"}`).join(", "));
    console.log("    e.g. " + names.slice(0, 15).join(", "));
    break;
  } catch (e) { console.log(`✗ ${key} try ${t + 1}: ${e.message}`); await new Promise(r => setTimeout(r, 30000)); }
}
