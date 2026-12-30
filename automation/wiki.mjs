/* English Wikipedia as a second source.
   - Category lists ("Arsenal F.C. players", "La Liga players") cross-check Wikidata's answers and add ones it misses.
   - Squad boxes, season pages and goal lists give answer lists for the newer prompt families.
   Wikipedia asks bots to go slowly, so every request waits its turn (about 2-3 a second) and backs off when told to. */
const API = "https://en.wikipedia.org/w/api.php?format=json&formatversion=2&maxlag=5&";
const UA = "OlimpicoPromptBot/1.0 (https://playolimpico.com; daily soccer trivia prompt builder)";
const HEADERS = { "User-Agent": UA, "Api-User-Agent": UA };
const sleep = ms => new Promise(r => setTimeout(r, ms));

let last = 0, chain = Promise.resolve();
function turn() { const p = chain.then(async () => { const wait = last + 350 - Date.now(); if (wait > 0) await sleep(wait); last = Date.now(); }); chain = p; return p; }
export async function wp(params) {
  for (let attempt = 0; attempt < 6; attempt++) {
    await turn();
    try {
      const r = await fetch(API + params, { headers: HEADERS, signal: AbortSignal.timeout(30000) });
      if (r.status === 429 || r.status === 503) { await sleep(4000 * (attempt + 1)); continue; }
      if (!r.ok) throw new Error(`Wikipedia ${r.status}`);
      const j = await r.json();
      if (j.error && j.error.code === "maxlag") { await sleep(5000); continue; }
      return j;
    } catch (e) { if (attempt === 5) throw e; await sleep(2000); }
  }
  throw new Error("Wikipedia kept saying slow down");
}

/* every article (or subcategory, ns=14) in a category, with its sort key ("Zaha, Wilfried") */
const catCache = new Map();
export async function category(name, ns = 0) {
  const key = ns + ":" + name;
  if (catCache.has(key)) return catCache.get(key);
  const out = []; let cont = "";
  do {
    const j = await wp(`action=query&list=categorymembers&cmtitle=${encodeURIComponent("Category:" + name)}&cmnamespace=${ns}&cmprop=title|sortkeyprefix&cmlimit=500${cont}`);
    out.push(...((j.query && j.query.categorymembers) || []).map(x => ({ title: x.title, sk: x.sortkeyprefix || "" })));
    cont = j.continue ? "&cmcontinue=" + encodeURIComponent(j.continue.cmcontinue) : "";
  } while (cont);
  catCache.set(key, out);
  return out;
}
export const categoryTitles = async name => new Set((await category(name)).map(x => x.title).filter(t => !/^List of /.test(t)));
export async function intersect(names) {
  let s = null;
  for (const n of names) { const t = await categoryTitles(n); s = s ? new Set([...s].filter(x => t.has(x))) : t; }
  return s || new Set();
}

/* page source */
export async function wikitext(title) {
  const j = await wp(`action=query&prop=revisions&rvprop=content&rvslots=main&redirects=1&titles=${encodeURIComponent(title)}`);
  const p = j.query && j.query.pages && j.query.pages[0];
  return p && p.revisions ? p.revisions[0].slots.main.content : null;
}
/* an article as plain text, section headings included */
export async function articleText(title) {
  const j = await wp(`action=query&prop=extracts&explaintext=1&redirects=1&titles=${encodeURIComponent(title)}`);
  const p = j.query && j.query.pages && j.query.pages[0];
  return (p && p.extract) || null;
}
/* follow redirects so hand-written names land on the real article title */
export async function canonicalTitles(titles) {
  const out = new Map();
  for (let i = 0; i < titles.length; i += 50) {
    const chunk = titles.slice(i, i + 50);
    const j = await wp(`action=query&redirects=1&titles=${encodeURIComponent(chunk.join("|"))}`);
    const q = j.query || {}, hop = new Map();
    for (const r of [...(q.normalized || []), ...(q.redirects || [])]) hop.set(r.from, r.to);
    const missing = new Set((q.pages || []).filter(p => p.missing).map(p => p.title));
    for (const t of chunk) { let x = t; for (let k = 0; k < 3 && hop.has(x); k++) x = hop.get(x); if (!missing.has(x)) out.set(t, x); }
  }
  return out;
}
/* the English Wikipedia title for a Wikidata item */
const titleCache = new Map();
export async function enwikiTitle(qid) {
  if (titleCache.has(qid)) return titleCache.get(qid);
  let r = null;
  for (let attempt = 0; attempt < 5 && !r; attempt++) {
    await turn();
    try { const res = await fetch(`https://www.wikidata.org/w/api.php?action=wbgetentities&ids=${qid}&props=sitelinks&sitefilter=enwiki&format=json`, { headers: HEADERS, signal: AbortSignal.timeout(20000) });
      if (res.ok && /json/.test(res.headers.get("content-type") || "")) r = await res.json(); else await sleep(3000 * (attempt + 1));
    } catch { await sleep(2000); }
  }
  if (!r) throw new Error("Wikidata didn't answer for " + qid);
  const t = r.entities && r.entities[qid] && r.entities[qid].sitelinks && r.entities[qid].sitelinks.enwiki ? r.entities[qid].sitelinks.enwiki.title : null;
  titleCache.set(qid, t);
  return t;
}
export const titleOf = article => decodeURIComponent(String(article).split("/wiki/")[1] || "").replace(/_/g, " ");

/* links inside a block of wikitext, as article titles */
export function links(text) {
  return [...String(text).matchAll(/\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]/g)].map(m => m[1].trim().replace(/_/g, " ")).map(t => t[0].toUpperCase() + t.slice(1))
    .filter(t => !/^(File|Image|Category|Template|Wikipedia|Help|Portal|wikt|w):/i.test(t));
}

/* a national squad box ({{National squad | p1 = [[Manuel Neuer|Neuer]] … | coach = …}}): players only */
export async function squadBox(template) {
  const w = await wikitext(template.startsWith("Template:") ? template : "Template:" + template);
  if (!w) return [];
  return [...w.matchAll(/^\s*\|\s*p\d+\s*=(.*)$/gm)].flatMap(m => links(m[1]).slice(0, 1));
}
/* the squad section of a club season page: every linked name in it (the caller keeps the footballers) */
export async function seasonSquad(page) {
  const w = await wikitext(page);
  if (!w) return [];
  const heads = [...w.matchAll(/^(={2,4})\s*([^=\n]+?)\s*\1\s*$/gm)];
  const want = /squad|players|appearances|statistics/i, avoid = /transfer|loan|youth|reserve|academy|women|staff only/i;
  const titles = new Set();
  for (let i = 0; i < heads.length; i++) {
    if (!want.test(heads[i][2]) || avoid.test(heads[i][2])) continue;
    const level = heads[i][1].length;
    let end = w.length;
    for (let k = i + 1; k < heads.length; k++) if (heads[k][1].length <= level) { end = heads[k].index; break; }
    const part = w.slice(heads[i].index, end);
    for (const t of links(part)) titles.add(t);
    /* {{sortname|Steven|Gerrard}} or {{sortname|First|Last|Link target}} */
    for (const m of part.matchAll(/\{\{\s*sortname\s*\|([^|}]+)\|([^|}]+)(?:\|([^|}=]*))?/gi)) { const t = (m[3] && m[3].trim()) || `${m[1].trim()} ${m[2].trim()}`; titles.add(t); }
    if (titles.size > 25) break;
  }
  return [...titles];
}
/* countries a player has scored against, from "List of international goals scored by …" ({{fb|CRO}} → Croatia) */
export async function intlGoalOpponents(player) {
  const w = await wikitext("List of international goals scored by " + player);
  if (!w) return [];
  const codes = [...new Set([...w.matchAll(/\{\{\s*fb\s*\|\s*([A-Z]{3})\s*(?:\|[^}]*)?\}\}/g)].map(m => m[1]))];
  if (!codes.length) return [];
  const out = new Set();
  for (let i = 0; i < codes.length; i += 40) {
    const j = await wp(`action=expandtemplates&prop=wikitext&text=${encodeURIComponent(codes.slice(i, i + 40).map(c => `{{fb|${c}}}`).join("\n"))}`);
    for (const t of links(j.expandtemplates ? j.expandtemplates.wikitext : "")) out.add(t);
  }
  return [...out];
}
/* every "… men's soccer players" college team category in the US */
export async function collegeTeamCategories() {
  const states = (await category("College men's soccer players in the United States", 14)).map(x => x.title.replace(/^Category:/, ""));
  const teams = new Set();
  for (const s of states) {
    if (!/players in /.test(s)) continue;
    for (const t of await category(s, 14)) if (!/junior college|women/i.test(t.title)) teams.add(t.title.replace(/^Category:/, ""));
  }
  return [...teams];
}
export async function playedCollege() {
  const all = new Set();
  for (const c of await collegeTeamCategories()) for (const t of await categoryTitles(c)) all.add(t);
  return all;
}

/* answers fetched by Wikipedia title: a SPARQL piece that turns titles into Wikidata items */
export const titlesCore = titles => `VALUES ?title { ${[...titles].map(t => JSON.stringify(t) + "@en").join(" ")} }\n  ?wpa schema:name ?title ; schema:isPartOf <https://en.wikipedia.org/> ; schema:about ?item .`;

/* links in a player's "Honours" section (trophies and individual awards; the caller keeps only those) */
export async function honours(player) {
  const w = await wikitext(player);
  if (!w) return [];
  const m = w.match(/^(={2,3})\s*Honou?rs(?: and achievements)?\s*\1\s*$/m);
  if (!m) return [];
  const rest = w.slice(m.index + m[0].length);
  const end = m[1].length === 2 ? rest.search(/^==[^=]/m) : rest.search(/^={2,3}[^=]/m);
  /* the trophy or award is the first link on each bullet line ("* [[La Liga]]: 2004–05, 2005–06"), or its plain text
     ("* Premier League: 1995–96"). */
  const canon = await canonicalTitles([...new Set(honourNames(end >= 0 ? rest.slice(0, end) : rest))]);
  return [...new Set(canon.values())];
}
/* the trophies and awards on the bullet lines of an Honours section that were won. "FA Cup: 2015–16; runner-up: 2004–05" was won
   (skipping the whole line lost Rooney's FA Cup); "FA Cup runner-up: 2004–05" and "Copa América: runner-up 2015" were not. */
export function honourNames(section) {
  const LOST = /runners?[- ]?up|finalist|third place|fourth place|bronze|silver medal/i, names = [];
  for (const full of section.split("\n")) {
    if (!/^\*/.test(full)) continue;
    const l = full.replace(/<ref[^>]*\/>/g, "").replace(/<ref[\s\S]*?<\/ref>/g, "").split(LOST)[0];
    if (l !== full.replace(/<ref[^>]*\/>/g, "").replace(/<ref[\s\S]*?<\/ref>/g, "") && !/\b(19|20)\d\d\b/.test(l)) continue;
    const plain = l.replace(/^\*+\s*/, "").replace(/\{\{[^}]*\}\}/g, "").replace(/<ref[\s\S]*$/, "").replace(/'{2,3}/g, "").split(/[:(–]/)[0].trim();
    const t = links(l)[0] || plain;
    if (t && t.length > 3) names.push(t);
  }
  return names;
}
/* debugging aid: the start of a player's Honours section */
export async function honoursPeek(player) {
  const w = await wikitext(player) || "";
  const i = w.search(/Honou?rs/);
  return { len: w.length, at: i, heads: [...w.matchAll(/^=+[^=\n]+=+\s*$/gm)].map(m => m[0]).join(" | ").slice(0, 600), text: i >= 0 ? w.slice(i - 50, i + 700) : "" };
}
/* every article within a category tree, a few levels down */
export async function categoryTree(root, depth = 2, skip = /women|female|ladies|girls|youth|under-\d|u-?\d\d|lists? of/i) {
  const seen = new Set([root]), pages = new Set();
  let level = [root];
  for (let d = 0; d <= depth && level.length; d++) {
    const next = [];
    for (const c of level) {
      for (const m of await category(c)) pages.add(m.title);
      if (d < depth) for (const s of await category(c, 14)) { const n = s.title.replace(/^Category:/, ""); if (!seen.has(n) && !skip.test(n)) { seen.add(n); next.push(n); } }
    }
    level = next;
  }
  return [...pages].filter(t => !skip.test(t));
}

/* second source for family facts Claude suggests: the player's Wikipedia article must say it ("his father, X, was a footballer") */
const FAMILY_RX = {
  father: /\b(his|whose) (late )?father\b[^.]{0,140}\b(footballer|played (professional(ly)?|for|as)|former (professional |international )?(player|striker|midfielder|defender|goalkeeper|forward))|\bson of (the )?(former )?[^.]{0,60}\b(footballer|international|striker|midfielder|defender|goalkeeper)/i,
  brother: /\b(his|whose) (older |younger |twin |elder )?brothers?\b[^.]{0,140}\b(footballer|plays? (professional(ly)?|for|as)|played (professional(ly)?|for|as))|\bbrother of (the )?[^.]{0,60}\b(footballer|striker|midfielder|defender|goalkeeper)/i,
};
export async function wikipediaSays(titles, relation) {
  const rx = FAMILY_RX[relation]; if (!rx) return new Set();
  const ok = new Set();
  for (let i = 0; i < titles.length; i += 20) {
    const j = await wp(`action=query&prop=extracts&explaintext=1&exlimit=20&redirects=1&titles=${encodeURIComponent(titles.slice(i, i + 20).join("|"))}`);
    const map = new Map();
    for (const r of [...((j.query && j.query.normalized) || []), ...((j.query && j.query.redirects) || [])]) map.set(r.to, r.from);
    for (const p of (j.query && j.query.pages) || []) if (p.extract && rx.test(p.extract)) { let t = p.title; ok.add(t); while (map.has(t)) { t = map.get(t); ok.add(t); } }
  }
  return ok;
}
