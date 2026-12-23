/* How many well-known footballers have no English label on Wikidata (only "mul")? Counts plus a few famous examples. */
import { sparql } from "../engine.mjs";
for (const min of [100, 60, 30]) {
  const r = await sparql(`SELECT (COUNT(DISTINCT ?item) AS ?all) (SUM(IF(BOUND(?en), 0, 1)) AS ?noEn) WHERE {
    ?item wdt:P106 wd:Q937857 ; wikibase:sitelinks ?sl . FILTER(?sl >= ${min})
    OPTIONAL { ?item rdfs:label ?en . FILTER(LANG(?en) = "en") } }`);
  console.log(`footballers with ${min}+ Wikipedias: ${r[0].all.value}, no English label: ${r[0].noEn.value}`);
}
const ex = await sparql(`SELECT ?item ?m ?sl WHERE { ?item wdt:P106 wd:Q937857 ; wikibase:sitelinks ?sl . FILTER(?sl >= 80)
  FILTER NOT EXISTS { ?item rdfs:label ?en . FILTER(LANG(?en) = "en") } ?item rdfs:label ?m . FILTER(LANG(?m) = "mul") } ORDER BY DESC(?sl) LIMIT 25`);
console.log("most famous without one:", ex.map(x => x.m.value).join(", "));
