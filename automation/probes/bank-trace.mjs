/* Traces the bank builder's title → Wikidata → row lookup for a few well-known names (no secret answers). */
import { canonicalTitles, titleOf } from "../wiki.mjs";
import { titlesToIds, buildRows, sparql } from "../engine.mjs";
const names = ["Lionel Messi", "Sergio Agüero", "Wayne Rooney", "Rafael van der Vaart"];
const canon = await canonicalTitles(names); console.log("canon", JSON.stringify([...canon]));
const ids = await titlesToIds([...canon.values()]); console.log("ids", ids.join(" "));
const vals = ids.map(q => "wd:" + q).join(" ");
const rows = await buildRows(`__CORE__VALUES ?item { ${vals} }__POST__`, [], { views: false });
console.log("rows", rows.map(r => `${r.qid} ${r.name} ${titleOf(r.article)}`).join(" | "));
const t = await sparql(`SELECT DISTINCT ?item WHERE { VALUES ?item { ${vals} } ?item wdt:P106 wd:Q937857 . }`);
console.log("player-typed", t.map(x => x.item.value.split("/").pop()).join(" "));
