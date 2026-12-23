/* Which part of the row query loses some items (Messi Q615, Agüero Q119562; Rooney Q266613 works)? */
import { sparql } from "../engine.mjs";
const V = "VALUES ?item { wd:Q615 wd:Q119562 wd:Q266613 }";
const tries = {
  label: `SELECT ?item ?label WHERE { ${V} ?item rdfs:label ?label . FILTER(LANG(?label) = "en") }`,
  sitelinks: `SELECT ?item ?sl WHERE { ${V} ?item wikibase:sitelinks ?sl . }`,
  article: `SELECT ?item ?article WHERE { ${V} ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . }`,
  alts: `SELECT ?item (COUNT(?alt) AS ?n) WHERE { ${V} OPTIONAL { ?item skos:altLabel ?alt . FILTER(LANG(?alt) = "en") } } GROUP BY ?item`,
  dob: `SELECT ?item (MIN(YEAR(?d)) AS ?b) WHERE { ${V} OPTIONAL { ?item wdt:P569 ?d } } GROUP BY ?item`,
  full: `SELECT ?item ?label ?sl ?article (GROUP_CONCAT(DISTINCT ?alt; separator="|") AS ?alts) (MIN(YEAR(?dob0)) AS ?born) WHERE {
  ${V}
  OPTIONAL { ?item wdt:P569 ?dob0 }
  ?item rdfs:label ?label . FILTER(LANG(?label) = "en")
  ?item wikibase:sitelinks ?sl .
  ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> .
  OPTIONAL { ?item skos:altLabel ?alt . FILTER(LANG(?alt) = "en") }
} GROUP BY ?item ?label ?sl ?article LIMIT 4000`,
};
for (const [k, q] of Object.entries(tries)) {
  try { const r = await sparql(q); console.log(k, r.map(x => x.item.value.split("/").pop() + (x.label ? ":" + x.label.value : "") + (x.sl ? ":sl" + x.sl.value : "") + (x.n ? ":alts" + x.n.value : "") + (x.article ? ":" + x.article.value.split("/").pop() : "")).join(" ")); }
  catch (e) { console.log(k, "ERROR", e.message); }
}
