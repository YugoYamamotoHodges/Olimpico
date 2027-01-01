/* Olímpico prompt engine (Node version of the Prompt Studio's Wikidata builder).
   Builds a prompt's full answer list from Wikidata, estimates how well-known each answer is
   from Wikipedia page views, and sets rarity tiers the same way the Studio does. */

import { intersect, titlesCore, titleOf } from "./wiki.mjs";
const WDQS = "https://query.wikidata.org/sparql";
const WDAPI = "https://www.wikidata.org/w/api.php";
const PV = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/";
/* Wikimedia asks automated clients to identify themselves */
const UA = "OlimpicoPromptBot/1.0 (https://playolimpico.com; daily soccer trivia prompt builder)";
const HEADERS = { "User-Agent": UA, "Api-User-Agent": UA };

export const sleep = ms => new Promise(r => setTimeout(r, ms));
let logFn = (...a) => console.log(...a);
export function setLogger(f) { logFn = f; }
const log = (...a) => logFn(...a);

/* ---------- name matching (same rules as the game and Studio) ---------- */
const STRIP = new Set(["fc", "afc", "cf", "sc", "the", "vs", "v", "versus"]);
export function norm(s) {
  let t = String(s).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/&/g, " and ").replace(/['’`.]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
  const parts = t.split(" ").filter(Boolean);
  const kept = parts.filter(w => !STRIP.has(w));
  return (kept.length ? kept : parts).join(" ");
}

/* ---------- Wikidata ---------- */
export async function sparql(q) {
  const url = WDQS + "?format=json&query=" + encodeURIComponent(q);
  let last = "";
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const r = url.length > 6000
        ? await fetch(WDQS, { method: "POST", headers: { ...HEADERS, Accept: "application/sparql-results+json", "Content-Type": "application/x-www-form-urlencoded" }, body: "format=json&query=" + encodeURIComponent(q), signal: AbortSignal.timeout(70000) })
        : await fetch(url, { headers: { ...HEADERS, Accept: "application/sparql-results+json" }, signal: AbortSignal.timeout(70000) });
      if (r.ok) return (await r.json()).results.bindings;
      last = "HTTP " + r.status;
      /* 504 = the query hit Wikidata's 60-second limit: asking again just burns another minute, so give up on it straight away */
      if (r.status === 504) throw new Error("Wikidata ran out of time on this query");
      if (r.status === 429) { await sleep(Math.min(+(r.headers.get("retry-after") || 10), 30) * 1000); continue; }
      if (r.status >= 500) { await sleep(5000 * (attempt + 1)); continue; }
      throw new Error("Wikidata query failed (" + r.status + ")");
    } catch (e) {
      if (/query failed|ran out of time/.test(e.message)) throw e;
      last = e.name === "TimeoutError" ? "timeout" : e.message;
      if (last === "timeout") throw new Error("Wikidata ran out of time on this query");
      await sleep(4000);
    }
  }
  throw new Error("Wikidata busy (" + last + ")");
}
const entityCache = {};
export async function searchEntity(text) {
  const url = `${WDAPI}?action=wbsearchentities&search=${encodeURIComponent(text)}&language=en&type=item&limit=8&format=json`;
  const r = await fetch(url, { headers: HEADERS, signal: AbortSignal.timeout(20000) }); if (!r.ok) throw new Error("Wikidata search failed (" + r.status + ")");
  return ((await r.json()).search || []).map(s => ({ id: s.id, label: s.label, desc: s.description || "" }));
}
/* find an item by name; `want` is a pattern its Wikidata description must match */
export async function findEntity(name, want, avoid = /$^/) {
  const key = name + "|" + want + "|" + avoid;
  if (key in entityCache) return entityCache[key];
  const res = await searchEntity(name);
  const hit = res.find(r => want.test(r.desc) && !avoid.test(r.desc + " " + r.label)) || null;
  entityCache[key] = hit ? { id: hit.id, label: cleanLabel(hit.label) } : null;
  return entityCache[key];
}
const NOT_MEN_FIRST_TEAM = /women|female|youth|reserve|under-\d|season|academy|basketball|futsal|handball|volleyball|rugby|ice hockey/i;
export const findClub = name => findEntity(name, /(football|soccer) (club|team)|football club/i, NOT_MEN_FIRST_TEAM).then(h => h && { ...h, label: displayClub(h.label) });
function displayClub(l) { return l.replace(/\s+(F\.C\.|A\.F\.C\.|FC|CF|AFC)$/, "").replace(/^FC\s+(?=Barcelona|Bayern|Porto)/, "").replace(/^AFC\s+/, ""); }

function query(cond, apps = [], withPos = false) {
  const sel = apps.map(n => `(MAX(?apps${n}) AS ?a${n}) (SUM(IF(BOUND(?apps${n}), 0, 1)) AS ?u${n})`).join(" ") + (withPos ? ' (GROUP_CONCAT(DISTINCT ?posv; separator=" ") AS ?poss)' : "");
  const opt = apps.map(n => `OPTIONAL { ?st${n} pq:P1350 ?apps${n} }`).join("\n  ");
  return `SELECT ?item ?label ?sl ?article (GROUP_CONCAT(DISTINCT ?alt; separator="|") AS ?alts) (MIN(YEAR(?dob0)) AS ?born) ${sel} WHERE {
  ${cond}
  ${opt}
  OPTIONAL { ?item wdt:P569 ?dob0 }
  OPTIONAL { ?item rdfs:label ?enLabel . FILTER(LANG(?enLabel) = "en") }
  OPTIONAL { ?item rdfs:label ?mulLabel . FILTER(LANG(?mulLabel) = "mul") }
  BIND(COALESCE(?enLabel, ?mulLabel) AS ?label)   # Wikidata now keeps many names only as "mul" (Messi, Agüero): English-only dropped them
  FILTER(BOUND(?label))
  ?item wikibase:sitelinks ?sl .
  ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> .
  OPTIONAL { ?item skos:altLabel ?alt . FILTER(LANG(?alt) IN ("en", "mul")) }
} GROUP BY ?item ?label ?sl ?article LIMIT 4000`;
}
export function cleanLabel(s) { return s.replace(/\s*\(.*?\)\s*$/, "").replace(/\s+(A\.F\.C\.|F\.C\.|AFC|FC)$/, "").replace(/\s+(men's\s+)?national\s+(association\s+)?(football|soccer)\s+team$/i, "").trim(); }

/* yearly English Wikipedia page views for each answer: the measure of how well known it is */
export async function fetchViews(rows) {
  const now = new Date(), end = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 0)), start = new Date(Date.UTC(end.getUTCFullYear() - 1, end.getUTCMonth() + 1, 1));
  const f = d => d.toISOString().slice(0, 10).replace(/-/g, "") + "00";
  let i = 0;
  const worker = async () => {
    while (i < rows.length) {
      const r = rows[i++];
      for (let attempt = 0; attempt < 3; attempt++) {
        try {
          const title = r.article.split("/wiki/")[1];
          const res = await fetch(`${PV}${title}/monthly/${f(start)}/${f(end)}`, { headers: HEADERS, signal: AbortSignal.timeout(20000) });
          if (res.status === 429) { await sleep(3000); continue; }
          if (res.ok) { const j = await res.json(); r.pv = (j.items || []).reduce((s, x) => s + x.views, 0); }
          else if (res.status === 404) r.pv = 0;
          break;
        } catch { await sleep(1000); }
      }
    }
  };
  await Promise.all(Array.from({ length: 8 }, worker));
}

/* ---------- query building blocks (same as the Studio) ---------- */
export const PLAYER = "wd:Q937857";
export function has(prop, val, n) { return `?item p:${prop} ?st${n} . ?st${n} ps:${prop} ${val} . FILTER NOT EXISTS { ?st${n} wikibase:rank wikibase:DeprecatedRank }`; }
export const IS_PLAYER = has("P106", PLAYER, 0);
export const NOT_WOMEN = "FILTER NOT EXISTS { ?item wdt:P21 wd:Q6581072 }";
export const POSITIONS = { Q201330: "goalkeeper", Q336286: "defender", Q193592: "midfielder", Q280658: "forward" };
const POS_TRIPLE = "?item p:P413 ?stp . ?stp ps:P413 ?posv . FILTER NOT EXISTS { ?stp wikibase:rank wikibase:DeprecatedRank }";
const posCache = {}, seniorCache = {}, mgrCache = {};
async function positionSet(pos) {
  if (!posCache[pos]) posCache[pos] = new Set((await sparql(`SELECT ?p WHERE { ?p wdt:P279* wd:${pos} }`)).map(x => x.p.value.split("/").pop()));
  return posCache[pos];
}
async function resolveSenior(cond) {
  for (const [tok, country, n] of [...cond.matchAll(/__SENIOR_NT_(Q\d+)_(\d+)__/g)]) {
    if (!seniorCache[country]) {
      const teams = await sparql(`SELECT ?nt ?l WHERE { ?nt wdt:P31 wd:Q135408445 ; wdt:P1532 wd:${country} . OPTIONAL { ?nt rdfs:label ?l . FILTER(LANG(?l) = "en") } }`);
      seniorCache[country] = teams.filter(x => !/under-|U-?\d\d|youth|olympic|amateur| B team/i.test(x.l ? x.l.value : "")).map(x => "wd:" + x.nt.value.split("/").pop());
    }
    const ids = seniorCache[country];
    if (!ids.length) throw new Error(`no senior national team on Wikidata for ${country}`);
    cond = cond.replace(tok, `VALUES ?nt${n} { ${ids.join(" ")} }\n  ?item p:P54 ?st${n} . ?st${n} ps:P54 ?nt${n} . FILTER NOT EXISTS { ?st${n} wikibase:rank wikibase:DeprecatedRank }`);
  }
  return cond;
}
/* English Wikipedia page titles -> Wikidata item ids, 50 at a time (titles with no item are dropped) */
export async function titlesToIds(titles) {
  const ids = [];
  for (let i = 0; i < titles.length; i += 50) {
    const batch = titles.slice(i, i + 50);
    let j = null;
    for (let attempt = 0; attempt < 3 && !j; attempt++) {
      try {
        const r = await fetch(`${WDAPI}?action=wbgetentities&sites=enwiki&titles=${encodeURIComponent(batch.join("|"))}&props=info&format=json`, { headers: HEADERS, signal: AbortSignal.timeout(20000) });
        if (r.ok) j = await r.json(); else await sleep(3000 * (attempt + 1));
      } catch { await sleep(2000); }
    }
    if (!j) throw new Error("Wikidata id lookup failed");
    for (const k of Object.keys(j.entities || {})) if (/^Q\d+$/.test(k)) ids.push(k);
  }
  return ids;
}
async function resolveManagers(cond) {
  const m = cond.match(/__MANAGERS_(Q\d+)__/); if (!m) return cond;
  const club = m[1];
  if (!mgrCache[club]) {
    let titles = [];
    try {
      const e = await fetch(`${WDAPI}?action=wbgetentities&ids=${club}&props=sitelinks&sitefilter=enwiki&format=json`, { headers: HEADERS, signal: AbortSignal.timeout(20000) }).then(r => r.json());
      const page = e.entities[club].sitelinks.enwiki.title;
      let cont = "";
      do {
        const r = await fetch(`https://en.wikipedia.org/w/api.php?action=query&list=categorymembers&cmtitle=${encodeURIComponent("Category:" + page + " managers")}&cmnamespace=0&cmlimit=500&format=json${cont}`, { headers: HEADERS, signal: AbortSignal.timeout(20000) }).then(r => r.json());
        titles.push(...((r.query && r.query.categorymembers) || []).map(x => x.title).filter(x => !/^List of /.test(x)));
        cont = r.continue ? "&cmcontinue=" + encodeURIComponent(r.continue.cmcontinue) : "";
      } while (cont);
      titles = await titlesToIds(titles);
    } catch { titles = []; /* fall back to the club's Wikidata head coaches */ }
    mgrCache[club] = titles;
  }
  const ids = mgrCache[club];
  /* the managers are looked up by item id: matching hundreds of page titles inside the query (the old way) made
     Wikidata time out on every manager prompt from Nov 2026, which stalled the whole autopilot */
  const sub = ids.length
    ? `VALUES ?item { ${ids.map(x => "wd:" + x).join(" ")} }`
    : `wd:${club} p:P286 ?stm . ?stm ps:P286 ?item . FILTER NOT EXISTS { ?stm wikibase:rank wikibase:DeprecatedRank }`;
  return cond.replace(m[0], sub);
}

/* ---------- building an answer list ---------- */
/* people who should never show up as a fun answer, whatever Wikidata lists them as */
export const BLOCKED = /^(Jimmy Savile)$/i;
export async function buildRows(cond, apps = [], { views = true } = {}) {
  const posTok = cond.match(/__POS_(Q\d+)__/), posSet = posTok ? await positionSet(posTok[1]) : null;
  if (posTok) cond = cond.replace(posTok[0], POS_TRIPLE);
  let b;
  if (cond.startsWith("__CORE__")) {
    const [core, post = ""] = cond.slice(8).split("__POST__");
    const ids = [...new Set((await sparql(`SELECT DISTINCT ?item WHERE {\n  ${core}\n} LIMIT 6000`)).map(x => "wd:" + x.item.value.split("/").pop()))];
    b = [];
    for (let i = 0; i < ids.length; i += 250) b.push(...await sparql(query(`VALUES ?item { ${ids.slice(i, i + 250).join(" ")} }\n  ${post}`, apps)));
  } else b = await sparql(query(await resolveManagers(await resolveSenior(cond)), apps, !!posTok));
  if (posSet) b = b.filter(x => (x.poss ? x.poss.value : "").split(" ").some(u => posSet.has(u.split("/").pop())));
  const seen = new Set(), rows = [];
  for (const x of b) {
    const qid = x.item.value.split("/").pop(); if (seen.has(qid)) continue; seen.add(qid);
    const name = cleanLabel(x.label.value);
    if (/^Q\d+$/.test(name)) continue;
    if (BLOCKED.test(name)) continue;
    let verified = true, appsShown = null;
    for (const n of apps) {
      const am = x["a" + n] ? +x["a" + n].value : null, unknown = x["u" + n] ? +x["u" + n].value > 0 : true;
      if (am === 0 && !unknown) { verified = null; break; }
      if (!(am > 0)) verified = false;
      appsShown = appsShown == null ? am : Math.min(appsShown, am ?? appsShown);
    }
    if (verified === null) continue;
    rows.push({ name, qid, sl: +x.sl.value, article: x.article.value, alts: (x.alts ? x.alts.value.split("|") : []).map(cleanLabel), pv: null, v: apps.length ? verified : true, apps: appsShown, born: x.born ? +x.born.value : null });
  }
  if (rows.length && views) await fetchViews(rows);   /* views: false = caller fetches later, after trimming the list */
  for (const r of rows) if (r.pv == null && views) r.pv = 30 * r.sl * r.sl;
  const merged = mergeSameName(rows);
  buildAliases(merged);
  return merged;
}
function buildAliases(rows) {
  const owners = new Map();
  const claim = (k, r) => { if (!k) return; const s = owners.get(k) || new Set(); s.add(r); owners.set(k, s); };
  for (const r of rows) {
    r.cand = new Set();
    for (const a of r.alts) { const k = norm(a); if (k && k.length >= 3 && k !== norm(r.name)) r.cand.add(a); }
    const toks = norm(r.name).split(" ");
    if (toks.length > 1 && toks[toks.length - 1].length >= 4) r.cand.add(toks[toks.length - 1]);
    claim(norm(r.name), r); for (const a of r.cand) claim(norm(a), r);
  }
  for (const r of rows) r.al = [...r.cand].filter(a => owners.get(norm(a)).size === 1 && !(owners.get(norm(a)).has(r) && rows.some(o => o !== r && norm(o.name) === norm(a)))).slice(0, 8);
  for (const r of rows) { delete r.cand; delete r.alts; }
}
/* rarity: how likely players are to give each answer, then tiers by cumulative share (identical to the Studio).
   share ∝ views^a × (languages+1)^b. "languages" = how many Wikipedias have a page (long-term, worldwide fame);
   views = English Wikipedia views over the last year (current buzz).
   Weights were fitted to players' real answers (Nov 2–6, about 650 answers across 13 prompts):
   the old rule (views^1) put 40% of real answers in Scorpion/Olímpico; these put 8–12% there, as intended.
   People and things (clubs, countries, grounds) are guessed differently, so each has its own weights. */
export const RARITY = { people: { a: 0.35, b: 1.0, w: 0 }, things: { a: 0.17, b: 1.8, w: 0 } };
/* calibrate.mjs writes fitted weights (including w, the AI estimate's weight) to rarity.json */
try { const f = new URL("./rarity.json", import.meta.url); const j = JSON.parse((await import("node:fs")).readFileSync(f, "utf8")); for (const k of ["people", "things"]) if (j[k]) RARITY[k] = { ...RARITY[k], ...j[k] }; } catch { /* defaults */ }
export function modelOf(m) { return typeof m === "number" ? { a: m, b: 0 } : m && m.a != null ? m : RARITY.people; }
const TOP_SHARE = 0.12;
export function tierRows(rows, model = RARITY.people) {
  const m = modelOf(model), useL = m.w && rows.some(r => r.l != null);
  /* lists without AI estimates use the weights fitted without them (a0, b0) */
  const A = useL || m.a0 == null ? m.a : m.a0, B = useL || m.b0 == null ? m.b : m.b0, W = m.w || 0;
  const z = rows.map(r => A * Math.log(Math.max(1, r.pv)) + B * Math.log((r.sl || 0) + 1) + (useL ? W * Math.log(Math.max(LLM_FLOOR, r.l ?? LLM_FLOOR)) : 0) + (r.assoc ? Math.log(r.assoc) : 0)), top = Math.max(...z);
  const shares = s => { const w = z.map(v => Math.exp(s * (v - top))), sum = w.reduce((x, y) => x + y, 0) || 1; return w.map(v => v / sum); };
  const cumTiers = sh => { const t = new Array(sh.length); let c = 0; for (const i of sh.map((_, i) => i).sort((i, j) => sh[j] - sh[i])) { t[i] = c < .5 ? 1 : c < .75 ? 2 : c < .9 ? 3 : 4; c += sh[i]; } return t; };
  const flat = shares(1);
  rows.forEach((r, i) => { r.share = flat[i]; });
  /* Tap-In must be genuinely common: re-rank with a sharper curve where the favourite gets 12% of answers
     (real top answers get 12-37%), and anything that misses Tap-In there drops to Through Ball.
     Rabona and Scorpion still come from the fitted shares, so rare answers stay honestly rare. */
  let s = 1;
  if (Math.max(...flat) < TOP_SHARE) { let lo = 1, hi = 40; for (let k = 0; k < 40; k++) { const m = (lo + hi) / 2; if (Math.max(...shares(m)) < TOP_SHARE) lo = m; else hi = m; } s = (lo + hi) / 2; }
  const tf = cumTiers(flat), ts = s === 1 ? tf : cumTiers(shares(s));
  rows.forEach((r, i) => { r.auto = Math.max(tf[i], Math.min(ts[i], 2)); });
  for (const r of rows) if (!r.manual) r.tier = r.auto;
}
/* the Studio's "Suggested Olímpico picks": rare-tier answers that are still the best known of the rare ones */
export function suggestions(rows) {
  /* when Wikipedia was checked too, only answers both sources agree on can be the Olímpico */
  /* "unsure" (Claude wasn't certain, kept for review) is a doubt mark, not a second-source check */
  const crossed = rows.some(r => r.c && r.c !== "unsure");
  /* the most findable of the rare answers: the most-read page within Scorpion (current players people still know) */
  return rows.filter(r => r.auto === 4 && !r.star && !r.aiFlag && r.c !== "ai" && r.c !== "unsure" && r.v !== false && (!crossed || r.c === "both")).sort((a, b) => b.pv - a.pv).slice(0, 8);
}

/* ---------- difficulty ---------- */
/* An answer counts as "well known" with this many English Wikipedia views over the last year
   (about 140 a day: Tim Howard, Kasey Keller or Real Oviedo clear it; most "born in Lagos" answers don't).
   A prompt is fair when plenty of its answers are well known. */
export const KNOWN_PV = 50000;
export function difficulty(rows) {
  const known = rows.filter(r => r.pv >= KNOWN_PV).length;
  const top = rows.slice().sort((a, b) => b.pv - a.pv);
  return { total: rows.length, known, top5: top.slice(0, 5).map(r => r.name) };
}

/* ---------- Studio-compatible database row ---------- */
export function toDbRow({ id, q, hint, template, params, rows, status = "draft", extraMeta = {}, day = null, slot = null, people = true }) {
  const model = people ? RARITY.people : RARITY.things;
  tierRows(rows, model);
  const answers = rows.map(r => [r.name, r.star ? 5 : r.tier, ...r.al]);
  const meta = { model, rows: rows.map(r => ({ n: r.name, q: r.qid, pv: r.pv, sl: r.sl, t: r.manual ? r.tier : null, s: !!r.star, a: r.article, v: r.v !== false, ap: r.apps ?? null, c: r.c || null, l: r.l ?? null, f: r.aiFlag ? 1 : null, as: r.assoc ?? null })), ...extraMeta };
  return { id, q, hint, answers, template, params, meta, status, day, slot, updated_at: new Date().toISOString() };
}
/* rebuild in-memory rows from a stored database row (for picking a fallback Olímpico) */
export function rowsFromDb(row) {
  const m = row.meta && row.meta.rows ? Object.fromEntries(row.meta.rows.map(x => [x.n, x])) : {};
  return (row.answers || []).map(([n, t, ...al]) => { const x = m[n] || {}; return { name: n, qid: x.q || null, pv: x.pv ?? Math.pow(10, 5 - Math.min(4, t)), sl: x.sl ?? (x.pv == null ? 30 - 5 * Math.min(4, t) : 0), article: x.a || "", al, star: t === 5 || !!x.s, manual: x.t != null, tier: x.t != null ? x.t : (t === 5 ? 4 : t), v: x.v !== false, apps: x.ap ?? null, c: x.c || null, l: x.l ?? null, aiFlag: !!x.f, assoc: x.as ?? null }; });
}

/* Olímpico candidates on a stored row, best first: the rarest tier, then the next one; most findable first within a tier.
   Only answers with no doubt flag on them: not added by Claude alone, not flagged by its review, and (when a second source
   was checked) confirmed by both sources. */
export function starCandidates(row, max = 10) {
  const rs = rowsFromDb(row); tierRows(rs, (row.meta && (row.meta.model || row.meta.gamma)) || RARITY.people);
  const crossed = rs.some(r => r.c && r.c !== "unsure");
  const ok = rs.filter(r => r.v !== false && !r.aiFlag && r.c !== "ai" && r.c !== "unsure" && (!crossed || r.c === "both"));
  const by = t => ok.filter(r => (r.star ? 4 : r.tier) === t).sort((a, b) => b.pv - a.pv);
  /* up to 6 from the rarest tier, then the next tier: Claude is rightly unsure about many of the most obscure answers */
  return [...by(4).slice(0, 6), ...by(3)].slice(0, max).map(r => r.name);
}
/* make `name` the only Olímpico on a stored row (null = none) */
export function setStar(row, name) {
  const rs = rowsFromDb(row); tierRows(rs, (row.meta && (row.meta.model || row.meta.gamma)) || RARITY.people);
  const tierOf = Object.fromEntries(rs.map(r => [r.name, r.manual ? r.tier : r.auto ?? r.tier]));
  row.answers = row.answers.map(a => a[0] === name ? [a[0], 5, ...a.slice(2)] : a[1] === 5 ? [a[0], Math.min(4, tierOf[a[0]] ?? 4), ...a.slice(2)] : a);
  if (row.meta && row.meta.rows) for (const m of row.meta.rows) m.s = m.n === name;
}

/* Star one Olímpico on a stored database row (the Studio's top suggestion), unless one is already starred.
   Returns the starred answer's name. */
export function pickOlimpico(row) {
  const already = (row.answers || []).find(a => a[1] === 5);
  if (already) return already[0];
  const rs = rowsFromDb(row); tierRows(rs, (row.meta && (row.meta.model || row.meta.gamma)) || RARITY.people);
  const pick = suggestions(rs)[0] || rs.filter(r => r.v !== false).sort((a, b) => a.share - b.share)[0];
  if (!pick) return null;
  const i = row.answers.findIndex(a => a[0] === pick.name);
  row.answers[i] = [row.answers[i][0], 5, ...row.answers[i].slice(2)];
  const m = row.meta && row.meta.rows && row.meta.rows.find(x => x.n === pick.name); if (m) m.s = true;
  return pick.name;
}

/* ---------- second source: English Wikipedia categories ----------
   Marks each answer: c = "both" (Wikidata and Wikipedia agree), "wd" (Wikidata only: kept as a correct answer, never the Olímpico),
   "wp" (Wikipedia only: added, since Wikidata missed it). Returns counts for the build log. */
export async function crossCheck(rows, cats, { extras = true, post = `${IS_PLAYER}\n  ${NOT_WOMEN}` } = {}) {
  const set = await intersect(cats);
  if (!set.size) return { checked: false, why: "no Wikipedia category " + cats.join(" + ") };
  const have = new Set();
  for (const r of rows) { const t = titleOf(r.article); have.add(t); r.c = set.has(t) ? "both" : "wd"; }
  let added = 0;
  const miss = [...set].filter(t => !have.has(t));
  if (extras && miss.length && miss.length <= 800) {
    const extra = await buildRows("__CORE__" + titlesCore(miss) + "__POST__" + post);
    const qids = new Set(rows.map(r => r.qid));
    const names = new Set(rows.map(r => norm(r.name)));
    for (const e of extra) if (!qids.has(e.qid) && !names.has(norm(e.name))) { e.c = "wp"; rows.push(e); names.add(norm(e.name)); added++; }
    /* aliases were made per batch: drop any that now clash with another answer */
    const count = new Map();
    for (const r of rows) for (const k of new Set([r.name, ...r.al].map(norm))) count.set(k, (count.get(k) || 0) + 1);
    for (const r of rows) r.al = r.al.filter(a => count.get(norm(a)) === 1);
  }
  const both = rows.filter(r => r.c === "both").length, wd = rows.filter(r => r.c === "wd").length;
  return { checked: true, both, wd, added, missed: miss.length - added };
}

/* which rarity weights a stored prompt should use, from what it asks for */
const THING_FUN = /^(club-|ground-|stadium-|scored-)/;
export function modelFor(template, params, q = "") {
  const p = params || {};
  if (template === "builtin") return /\b(club|country|countries|stadium|ground|team|skill|kit|derby|nickname|position|league)s?\b/i.test(q) && !/\b(player|manager|coach|scorer|winner of the)\b/i.test(q) ? RARITY.things : RARITY.people;
  if (template === "fun" || p.fun) return THING_FUN.test(p.fun || (p.a && p.a.id) || "") ? RARITY.things : RARITY.people;
  if (template === "custom" && /Q476028|Q6979593|P115|P1083/.test(p.cond || "")) return RARITY.things;
  return RARITY.people;
}

/* use the English Wikipedia title as the answer's name (Wikidata's English label is sometimes odd: "Emirates"),
   keeping the old label as an accepted spelling */
export function titleNames(rows) {
  for (const r of rows) {
    const t = cleanLabel(titleOf(r.article));
    if (t && t !== r.name) { r.al = [...new Set([r.name, ...r.al].filter(a => norm(a) !== norm(t)))]; r.name = t; }
    r.al = r.al.map(a => a.replace(/\.$/, "")).filter(a => !/national (football|soccer) team/i.test(a)).slice(0, 8);
  }
}

/* Two different people (or grounds) with the same name ("John Hughes", Frank Lampard Sr. and Jr., four "Victoria Park"s)
   would show up as the same answer twice. Keep one answer per name: the better-known one, carrying the others' spellings. */
export function mergeSameName(rows) {
  const keep = new Map();
  for (const r of rows) {
    const k = norm(r.name), o = keep.get(k);
    if (!o) { keep.set(k, r); continue; }
    const [a, b] = (r.pv || 0) > (o.pv || 0) ? [r, o] : [o, r];
    a.alts = [...new Set([...(a.alts || []), ...(b.alts || [])])];
    a.al = [...new Set([...(a.al || []), ...(b.al || [])])];
    if (b.c === "both" || a.c === "both") a.c = "both";
    a.star = a.star || b.star;
    keep.set(k, a);
  }
  return [...keep.values()];
}

/* ---------- the reference database (automation/refdb, rebuilt weekly) ----------
   For club, two-club and national-team prompts: drop answers it flags (academy-only, errors), add answer-ready
   ones the Wikidata query missed, and mark how many sources agree (c = "both" when 2+). */
import { readFileSync as _read, existsSync as _exists } from "node:fs";
let REFDB;
export function refdb() {
  if (REFDB !== undefined) return REFDB;
  const f = process.env.REFDB_FILE || new URL("./state/refdb.json", import.meta.url).pathname;
  REFDB = _exists(f) ? JSON.parse(_read(f, "utf8")) : null;
  return REFDB;
}
/* team key -> { ready: Map(qid -> row), flagged: Set(qid) }. A row whose state (r[8]) is null is neither: nobody knows
   whether he played, so he isn't added, and stays when another source has him. */
export function refdbTeam(key) {
  const db = refdb(); const list = db && db.teams[key];
  if (!list) return null;
  const ready = new Map(), flagged = new Set();
  for (const r of list) { if (r[8]) ready.set(r[0], r); else if (r[8] === 0) flagged.add(r[0]); }
  for (const q of ready.keys()) flagged.delete(q);
  return { ready, flagged };
}
export async function reconcile(rows, teamKeys, { add = true, post = `${IS_PLAYER}\n  ${NOT_WOMEN}`, views = true, only = null } = {}) {
  const ts = teamKeys.map(refdbTeam);
  if (ts.some(t => !t)) return { used: false };
  const ready = new Map([...ts[0].ready].filter(([q]) => ts.every(t => t.ready.has(q))));
  const flagged = new Set(ts.flatMap(t => [...t.flagged]));
  const before = rows.length;
  const kept = rows.filter(r => !(flagged.has(r.qid) && !ready.has(r.qid) && !r.star));
  const dropped = before - kept.length;
  rows.length = 0; rows.push(...kept);
  let added = 0;
  const have = new Set(rows.map(r => r.qid));
  const miss = [...ready.keys()].filter(q => !have.has(q) && (!only || only(q)));   /* only: a position, an era */
  if (add && miss.length) {
    const extra = await buildRows("__CORE__VALUES ?item { " + miss.map(q => "wd:" + q).join(" ") + " }__POST__" + post, [], { views });
    const names = new Set(rows.map(r => norm(r.name)));
    for (const e of extra) if (!names.has(norm(e.name))) { rows.push(e); names.add(norm(e.name)); added++; }
  }
  uniqueAliases(rows);
  for (const r of rows) {
    const ms = ts.map(t => t.ready.get(r.qid));
    const srcs = ms.filter(Boolean).map(x => x[2].split(",").length); r.c = srcs.length === ts.length && Math.min(...srcs) >= 2 && ms.every(m => m[9] !== 0) ? "both" : "wd";   /* m[9]: the football database's own "sure" mark */
    /* appearances: the most any source records (Wikidata league games or Transfermarkt games since 2012); for two clubs, the smaller */
    const ap = ms.map(m => (m ? Math.max(m[3] || 0, m[5] || 0) : 0));
    if (ms.every(Boolean) && Math.min(...ap) > 0) { r.apps = Math.min(...ap); r.v = true; }
    else if (ms.every(Boolean) && r.v === false) r.v = true;   /* confirmed by the database, count unknown */
    r.assoc = assocFactor(r.apps);
  }
  return { used: true, dropped, added, both: rows.filter(r => r.c === "both").length };
}

/* the positions the football database gives a player ("MF": midfielder first, then forward), by Wikidata's position ids;
   null when it doesn't know him */
const POS_LETTER = { Q201330: "G", Q336286: "D", Q193592: "M", Q280658: "F" };
/* main: as his first position */
export function playsAt(qid, pos, main = false) { const p = ((refdb() || {}).positions || {})[qid]; return p ? (main ? p[0] === POS_LETTER[pos] : p.includes(POS_LETTER[pos])) : null; }

/* letter, decade and number prompts about one team: whoever the football database isn't sure about can't be the Olímpico */
export function doubtUnsure(rows, key) {
  const db = refdb(); if (!db || !db.football || !db.teams[key]) return;
  const sure = new Set(db.teams[key].filter(r => r[9]).map(r => r[0]));
  for (const r of rows) if (!r.c && !sure.has(r.qid)) r.c = "unsure";
}

/* managers: mark the ones the football database is sure about, and add those Wikipedia's category misses */
export async function checkManagers(rows, club) {
  const list = ((refdb() || {}).managers || {})[club];
  if (!list) return { used: false };
  const sure = new Set(list.filter(m => m[4]).map(m => m[0])), have = new Set(rows.map(r => r.qid));
  for (const r of rows) r.c = sure.has(r.qid) ? "both" : "wd";
  const miss = [...sure].filter(q => !have.has(q)), names = new Set(rows.map(r => norm(r.name)));
  let added = 0;
  if (miss.length) for (const e of await buildRows("__CORE__VALUES ?item { " + miss.map(q => "wd:" + q).join(" ") + " }__POST__", [], { views: false }))
    if (!names.has(norm(e.name))) { e.c = "both"; rows.push(e); names.add(norm(e.name)); added++; }
  uniqueAliases(rows);
  return { used: true, added, both: rows.filter(r => r.c === "both").length };
}
/* aliases are made per batch: drop any that fit more than one answer */
export function uniqueAliases(rows) {
  const count = new Map();
  for (const r of rows) for (const k of new Set([r.name, ...r.al].map(norm))) count.set(k, (count.get(k) || 0) + 1);
  for (const r of rows) r.al = r.al.filter(a => count.get(norm(a)) === 1);
}

/* AI estimates (r.l, % of players expected to give the answer) come from ai.mjs; this floor stands in for answers it didn't rate */
export const LLM_FLOOR = 0.05;

/* clubs as people say them: Wikipedia's title without "FC"/"CF"/"A.F.C." ("Real Madrid Club de Fútbol" -> "Real Madrid") */
export function clubNames(rows) {
  const tidy = s => s.replace(/\s*\(.*?\)\s*$/, "").replace(/\s+(F\.C\.|A\.F\.C\.|FC|CF|AFC|SFC|K\.?V\.?|C\.F\.|S\.C\.)$/, "").replace(/^(FC|AFC|SK|SC|AC|AS|OGC|RC|R\.S\.C\.|ŠK|SS|SSC|US)\s+(?=\S{4,})/, "").trim();
  for (const r of rows) {
    const t = tidy(titleOf(r.article) || r.name);
    if (t && t !== r.name) { r.al = [...new Set([r.name, ...r.al].filter(a => norm(a) !== norm(t)))].slice(0, 8); r.name = t; }
  }
}


/* ---------- eras and the answer cap ----------
   Players' audience is roughly 16-40, so player prompts cover a recent era, chosen per prompt as the earliest of
   ERAS that keeps the list at CAP answers or fewer (more than that is mostly noise and data errors). */
export const CAP = 300;
export const ERAS = [1990, 2000, 2010];
/* is this reference-database membership in the era? [qid, name, sources, apps_wd, goals_wd, apps_tm, start, end, ready] */
export function activeSince(m, Y, born) {
  if (m[7] != null && m[7] >= Y) return true;           /* spell ended in or after Y */
  if (m[6] != null && m[6] >= Y) return true;           /* or started in or after Y */
  if (m[5]) return Y <= 2012;                           /* Transfermarkt saw him play for them (2012 on) */
  if (m[6] != null && m[7] == null) return m[6] >= Y - 4;   /* open-ended spell: assume a few seasons */
  if (m[6] == null && m[7] == null && born) return born >= Y - 18;
  return false;
}
export function startedSince(m, Y) { return (m[6] != null && m[6] >= Y) || (m[6] == null && !!m[5] && Y <= 2012); }
/* rows in the era for every team (two-club prompts need both spells in the era); people missing from the database: by birth year */
export function eraFilter(rows, teamKeys, Y, test = activeSince) {
  const db = refdb(); const born = (db && db.born) || {};
  const maps = teamKeys.map(k => new Map(((db && db.teams[k]) || []).map(m => [m[0], m])));
  return rows.filter(r => maps.every(mp => { const m = mp.get(r.qid); const b = r.born ?? (+born[r.qid] || null); return m ? test(m, Y, b) : (b != null && b >= Y - 18); }));
}


/* How tied an answer is to the club or country: players rarely name someone who played twice for them (Ivan Toney, 2 games for
   Newcastle), however famous. Multiplies the estimated share: full at 60+ games, about a fifth at 2 games, unchanged if unknown.
   Prior weight, to be refitted once more club prompts have been played (calibrate.mjs). */
export const ASSOC = { full: 60, power: 0.5 };
export function assocFactor(apps) { return apps > 0 ? Math.pow(Math.min(apps, ASSOC.full) / ASSOC.full, ASSOC.power) : null; }
