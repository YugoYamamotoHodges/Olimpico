/* dev test: small reference database build, then the new prompt families against it, then a dry calibration */
import { execSync } from "node:child_process";
import fs from "node:fs";
execSync("python3 -m pip install --quiet duckdb", { stdio: "inherit" });
/* the official weekly database for teams, plus a small dev build for the new scored-against data */
execSync("python3 refdb/build.py --out /tmp/devref --only Q30 > probes/out/refdb-log.txt 2>&1 || tail -40 probes/out/refdb-log.txt", { stdio: "inherit" });
execSync("git fetch -q --depth 1 origin refdb-data && git show FETCH_HEAD:answers.json > /tmp/official.json");
const db = JSON.parse(fs.readFileSync("/tmp/official.json", "utf8"));
db.scored = JSON.parse(fs.readFileSync("/tmp/devref/answers.json", "utf8")).scored;
process.env.REFDB_FILE = "/tmp/merged.json"; fs.writeFileSync(process.env.REFDB_FILE, JSON.stringify(db));
console.log("scored-against stars:", Object.entries(db.scored || {}).map(([k, v]) => `${k} ${v.length}`).join(", "));
const { allIdeas } = await import("../catalog.mjs");
const { buildRows, difficulty, toDbRow, pickOlimpico, clubNames } = await import("../engine.mjs");
const want = (process.env.ONLY || "fun:honours-lionel-messi,fun:honours-david-beckham,fun:honours-andrea-pirlo,fun:honours-pele,fun:honours-luka-modric,fun:awards").split(",");
/* how many clubs / countries have complete enough data for each stats and decade idea */
const ids = allIdeas().filter(i => /^fun:(apps100|goals50|caps50|intlgoals20|debut|joined)-/.test(i.key));
const okCount = {};
for (const i of ids) { const s = await i.make(); const why = await s.prepare(s); const k = i.key.split("-")[0]; okCount[k] = okCount[k] || [0, 0]; okCount[k][1]++; if (!why) okCount[k][0]++; }
console.log("ideas with complete-enough data:", Object.entries(okCount).map(([k, [a, b]]) => `${k.slice(4)} ${a}/${b}`).join(", "));
for (const idea of allIdeas().filter(i => want.includes(i.key))) {
  const t0 = Date.now();
  try {
    const s = await idea.make();
    const why = s.prepare ? await s.prepare(s) : null;
    if (why) { console.log(`✗ ${s.id}: ${why}`); continue; }
    let rows = await buildRows(s.cond, s.apps || []);
    if (s.keep) rows = rows.filter(s.keep);
    if (s.clubNames) clubNames(rows);
    const d = difficulty(rows);
    const row = toDbRow({ id: s.id, q: s.q, rows, people: s.people !== false, template: "fun", params: s.params });
    const star = pickOlimpico(row);
    const tiers = [1, 2, 3, 4].map(k => row.answers.filter(a => a[1] === k).length);
    const ok = rows.length >= s.min && d.known >= s.minKnown;
    console.log(`${ok ? "✓" : "✗"} ${s.id} "${s.q}" · ${rows.length} answers (list ${s.source ?? "-"}) · known ${d.known} · tiers ${tiers.join("/")} · ★ ${star} · ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    console.log("    tap-in: " + row.answers.filter(a => a[1] === 1).slice(0, 10).map(a => a[0]).join(", "));
    console.log("    others: " + row.answers.filter(a => a[1] >= 3).sort(() => .5 - Math.random()).slice(0, 10).map(a => a[0]).join(", "));
  } catch (e) { console.log(`✗ ${idea.key}: ERROR ${e.message}`); }
}

