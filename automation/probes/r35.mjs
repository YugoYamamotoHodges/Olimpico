/* collect data for the 2026-11-15 conference-final custom prompts (read-only) */
import { execSync } from "node:child_process";
import { writeFileSync } from "node:fs";
execSync("git fetch -q --depth 1 origin refdb-data && git show FETCH_HEAD:answers.json > /tmp/refdb.json"); process.env.REFDB_FILE = "/tmp/refdb.json";
const E = await import("../engine.mjs"), W = await import("../wiki.mjs"), C = await import("../catalog.mjs");
const out = {}; const UA = { "User-Agent": "Mozilla/5.0 (OlimpicoBot; playolimpico.com)" };
const save = (k, v) => { out[k] = v; writeFileSync("probes/out/custom.json", JSON.stringify(out)); };
const slim = rs => rs.map(r => ({ name: r.name, qid: r.qid, pv: r.pv, sl: r.sl, article: r.article, born: r.born, apps: r.apps, female: r.female }));
const step = async (name, f) => { try { await f(); } catch (e) { console.log("STEP FAILED", name, e.message); } };

await step("fdu", async () => {
  for (const y of [2022, 2023, 2024, 2025, 2026]) for (const [k, u] of [["roster", `https://fduknights.com/sports/mens-soccer/roster/${y}`], ["stats", `https://fduknights.com/sports/mens-soccer/stats/${y}`]]) {
    try { const r = await fetch(u, { headers: UA }); const t = await r.text(); writeFileSync(`probes/out/fdu-${k}-${y}.html`, t); console.log("FDU", k, y, r.status, t.length); } catch (e) { console.log("FDU", k, y, "ERR", e.message); }
  }
});

/* final scorers from the match box (own goals and shoot-outs left out) */
function scorers(w) {
  const names = new Set();
  for (const m of w.matchAll(/\|\s*goals[12]\s*=([\s\S]*?)(?=\n\s*\|\s*(?:goals[12]|stadium|location|attendance|referee|penaltyscore|penalties[12]|report|result|aet)\b|\n\}\})/g)) {
    for (const line of m[1].split(/<br\s*\/?>|\n/)) {
      if (/o\.g\.|own goal|\{\{\s*og\b/i.test(line)) continue;
      const l = line.match(/\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]/); if (l) names.add(l[1].trim());
    }
  }
  return [...names];
}
async function finals(fmt, years) { const res = {}; for (const y of years) { const t = fmt(y); const w = await W.wikitext(t); res[y] = w ? scorers(w) : null; console.log(t, res[y] && res[y].join(", ")); } return res; }
async function rowsFor(titles, post = E.IS_PLAYER) { const canon = await W.canonicalTitles([...titles]); const rs = await E.buildRows(`__CORE__${W.titlesCore(new Set(canon.values()))}__POST__${post}`, [], { views: true }); return slim(rs); }

await step("finals", async () => {
  const wc = await finals(y => `${y} FIFA World Cup final`, [1930, 1934, 1938, 1954, 1958, 1962, 1966, 1970, 1974, 1978, 1982, 1986, 1990, 1994, 1998, 2002, 2006, 2010, 2014, 2018, 2022, 2026]);
  const w50 = await W.wikitext("Uruguay v Brazil (1950 FIFA World Cup)"); wc[1950] = w50 ? scorers(w50) : null; console.log("1950", wc[1950]);
  const ucl = await finals(y => `${y} UEFA Champions League final`, Array.from({ length: 34 }, (_, i) => 1993 + i));
  const ec = await finals(y => `${y} European Cup final`, Array.from({ length: 37 }, (_, i) => 1956 + i));
  save("wcFinals", wc); save("uclFinals", ucl); save("ecFinals", ec);
  save("wcRows", await rowsFor(new Set(Object.values(wc).flat().filter(Boolean))));
  save("uclRows", await rowsFor(new Set(Object.values(ucl).flat().filter(Boolean))));
  save("ecRows", await rowsFor(new Set(Object.values(ec).flat().filter(Boolean))));
});

await step("newcastle", async () => {
  const id = "Q18716"; const idea = C.allIdeas().find(i => i.key === "club:" + id); if (!idea) throw new Error("no Newcastle idea");
  const spec = await idea.make();
  let rs = await E.buildRows(spec.cond, spec.apps, { views: false }); const rk = await E.reconcile(rs, [id], { views: false });
  rs = E.eraFilter(rs, [id], 2000); await E.fetchViews(rs); console.log("newcastle", rs.length, rk.used); save("newcastle", slim(rs));
});

for (const [k, q] of [["nj", "Q1408"], ["ny", "Q1384"]]) await step(k, async () => {
  const rs = await E.buildRows(`?item wdt:P19/wdt:P131* wd:${q} .\n  ${E.IS_PLAYER}\n  ?item wdt:P54 ?anyteam .`, [], { views: true });
  console.log(k, rs.length); save(k, slim(rs));
});

await step("college", async () => {
  const sp = await C.allIdeas().find(i => i.key === "fun:college-pl").make(); const why = await sp.prepare(sp); console.log("college prepare", why || "ok");
  const rs = await E.buildRows(sp.cond, [], { views: true }); save("collegePl", slim(rs));
  const col = {}; for (const c of await W.collegeTeamCategories()) for (const t of await W.categoryTitles(c)) (col[t] ||= []).push(c);
  const key = r => decodeURIComponent((r.article || "").split("/wiki/").pop() || "").replace(/_/g, " ");
  save("collegeOf", Object.fromEntries(rs.map(r => [r.name, col[key(r)] || col[r.name] || []]))); console.log("collegePl", rs.length);
});
console.log("done", Object.keys(out));
