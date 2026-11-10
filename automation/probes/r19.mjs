/* dev test: appearances + "how tied" rarity, playability gate, Claude-written prompts */
import { execSync } from "node:child_process";
execSync("git fetch -q --depth 1 origin refdb-data && git show FETCH_HEAD:answers.json > /tmp/refdb.json");
process.env.REFDB_FILE = "/tmp/refdb.json";
const { allIdeas } = await import("../catalog.mjs");
const { buildIdea } = await import("../buildidea.mjs");
const { toDbRow, pickOlimpico } = await import("../engine.mjs");
const { writePrompts, recipeIdea } = await import("../recipes.mjs");
const { spent } = await import("../ai.mjs");
const TIER = ["", "Tap-In", "Through", "Rabona", "Scorpion", "Olímpico"];
async function show(s, r, watch = []) {
  if (!r.ok) return console.log(`✗ ${s.id} "${s.q}": ${r.reason}`);
  const row = toDbRow({ id: s.id, q: s.q, rows: r.answers, people: s.people !== false, template: s.tpl, params: s.params });
  const star = pickOlimpico(row);
  console.log(`✓ "${s.q}" · ${r.answers.length} answers · tiers ${[1, 2, 3, 4].map(k => row.answers.filter(a => a[1] === k).length).join("/")} · ★ ${star} · rated ${JSON.stringify(s.rating)}`);
  console.log("   tap-ins: " + row.answers.filter(a => a[1] === 1).map(a => a[0]).join(", "));
  for (const n of watch) { const a = row.answers.find(x => x[0] === n), m = row.meta.rows.find(x => x.n === n); console.log(`   ${n}: ${a ? TIER[a[1]] : "not on list"}${m ? ` · apps ${m.ap ?? "?"} · AI ${m.l}% · views ${m.pv}` : ""}`); }
}
for (const [key, watch] of [["club:Q18716", ["Ivan Toney", "Anthony Elanga", "Alan Shearer", "Bruno Guimarães", "Joelinton"]], ["nat:Q22:Q193592", []]]) {
  const s = await allIdeas().find(i => i.key === key).make();
  await show(s, await buildIdea(s, console.log), watch);
}
const written = await writePrompts(["Name a player who has played for Newcastle United since 2010", "Name a player from Germany's 2014 World Cup-winning squad"], 6);
console.log("\nClaude wrote:", JSON.stringify(written, null, 0).slice(0, 2500));
for (const r of written.slice(0, 4)) { const i = recipeIdea(r); const s = await i.make(); await show(s, await buildIdea(s, console.log)); }
console.log("spent:", JSON.stringify(spent()));
