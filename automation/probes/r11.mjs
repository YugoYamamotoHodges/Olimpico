import { allIdeas } from "../catalog.mjs";
import { sparql } from "../engine.mjs";
for (const k of ["fun:honours-david-beckham", "fun:honours-lionel-messi"]) {
  const i = allIdeas().find(x => x.key === k); const s = await i.make(); console.log(k, await s.prepare(s));
  const core = s.cond.slice(8).split("__POST__")[0];
  console.log(core.slice(-600));
  for (const [lab, q] of [["full", core], ["no filters", core.replace(/FILTER NOT EXISTS[^\n]*\n/, "").replace(/FILTER EXISTS[^\n]*/, "")]]) {
    try { const r = await sparql(`SELECT DISTINCT ?item WHERE {\n ${q}\n} LIMIT 6000`); console.log(lab, r.length); } catch (e) { console.log(lab, "ERR", e.message); }
  }
}
