/* Exact answer lists from Wikipedia, for bank prompts whose answers are a matter of record.
   Claude's memory got these wrong (Dec 2026: Ziyech and Matić were the Olímpico for titles they never won, and Kanté was
   refused for the Premier League with two clubs), so a recipe with a `facts` field reads the record instead:

     facts: {
       all:  [category, …]      in every one of these categories
       any:  [category, …]      in at least one of these
       page: [page, …]          named on one of these pages (and in the categories above). Being named isn't proof, so the
                                Olímpico still has to be proved by its own article
       college: true            played for a US college team (every "… men's soccer players" team category)
       honours: [{ comp, from, clubs }]   the article's own Honours section must list `comp` (exact competition article
                                names), won in a season starting in `from` or later, with at least `clubs` different clubs
       plus: true               also ask Claude for answers the categories miss (those are checked as usual)
     }
   Answers come back as { title, aka: [], sure: true }. An article with no Honours section to read is left out: those are players
   nobody would name (781 of the 5,184 Premier League players, 39 of the 962 European champions). */
import { categoryTitles, playedCollege, wikitext, links, canonicalTitles, wp } from "./wiki.mjs";

const clean = s => s.replace(/<!--[\s\S]*?-->/g, "").replace(/<ref[^>]*\/>/g, "").replace(/<ref[\s\S]*?<\/ref>/g, "");
const plain = s => s.replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1").replace(/'{2,}/g, "").replace(/&nbsp;/g, " ").trim();
/* headings in an Honours section that aren't a club the player won something with as a player */
const NOT_CLUB = /individual|record|award|manager|coach|assistant|orders|decoration|notes|statistics|youth|junior|\bu-?\d\d\b|under-\d/i;

/* The clubs a player won a competition with, from the wikitext of his article: Map(club -> [season start years]).
   Returns null when there is no Honours section to read. Runner-up seasons don't count. */
export function honourClubs(wikitext, comps, from = 0) {
  const w = clean(wikitext), names = comps.map(c => c.toLowerCase());
  const h = w.match(/^(={2,3})\s*Honou?rs[^=\n]*\1\s*$/mi);
  if (!h) return null;
  let part = w.slice(h.index + h[0].length);
  const end = h[1].length === 2 ? part.search(/^==[^=]/m) : part.search(/^={2,3}[^=]/m);
  if (end >= 0) part = part.slice(0, end);
  const out = new Map();
  let club = null, off = false;   /* off = inside a "Manager" or "Individual" part */
  for (const line of part.split("\n")) {
    if (/^=+/.test(line)) { const t = plain(line.replace(/=+/g, "")); off = NOT_CLUB.test(t); club = off || /^(player|club|international|country|senior)s?$/i.test(t) ? null : t; continue; }
    if (!/^\s*\*/.test(line)) {
      const t = plain(line.replace(/^[;:]+/, "")).replace(/\s*\(.*\)$/, "").replace(/:$/, "").trim();
      if (t && t.length < 60 && !/^[{|}]/.test(t) && (/'''/.test(line) || /^;/.test(line))) club = NOT_CLUB.test(t) ? null : t;
      continue;
    }
    if (off || !club) continue;
    /* "* [[UEFA Champions League]]: 2004–05; runner-up: 2006–07" → only what comes before the runner-up part */
    const won = line.split(/runners?[- ]?up/i)[0];
    const label = won.replace(/^[\s*]+/, "").split(/:(?![^[]*\]\])/)[0];
    const link = label.match(/^\s*'*\[\[([^\]|#]+)/), what = (link ? link[1] : plain(label)).trim().replace(/_/g, " ").replace(/^\d{4}([–-]\d{2,4})?\s+/, "").toLowerCase();   /* "[[2011–12 Premier League|Premier League: 2011–12]]" too */
    if (!names.includes(what)) continue;
    const text = plain(won).replace(/\b((?:19|20)\d\d)[–-](?:\d{4}|\d\d)\b/g, "$1");
    const years = [...text.matchAll(/\b((?:19|20)\d\d)\b/g)].map(m => +m[1]).filter(y => y >= from);
    if (years.length) out.set(club, [...new Set([...(out.get(club) || []), ...years])]);
  }
  return out;
}

/* does an article meet every honours condition? true / false, or null when it can't be read */
export function meetsHonours(wikitext, honours) {
  let unknown = false;
  for (const h of honours) {
    const c = honourClubs(wikitext, [].concat(h.comp), h.from || 0);
    if (!c) { unknown = true; continue; }
    if (c.size < (h.clubs || 1)) return false;
  }
  return unknown ? null : true;
}

/* the wikitext of many articles at once: Map(title -> text) */
export async function wikitexts(titles) {
  const out = new Map();
  for (let i = 0; i < titles.length; i += 50) {
    let cont = "";
    do {
      const j = await wp(`action=query&prop=revisions&rvprop=content&rvslots=main&titles=${encodeURIComponent(titles.slice(i, i + 50).join("|"))}${cont}`);
      for (const p of (j.query && j.query.pages) || []) if (p.revisions) out.set(p.title, p.revisions[0].slots.main.content);
      cont = j.continue ? "&" + Object.entries(j.continue).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&") : "";
    } while (cont);
  }
  return out;
}

const cat = async name => { const s = await categoryTitles(name); if (!s.size) throw new Error(`Wikipedia category is empty or renamed: ${name}`); return s; };

export async function factList(f) {
  let set = null;
  const keep = s => { set = set ? new Set([...set].filter(t => s.has(t))) : new Set(s); };
  for (const c of f.all || []) keep(await cat(c));
  if (f.any) { const u = new Set(); for (const c of f.any) for (const t of await cat(c)) u.add(t); keep(u); }
  if (f.page) {
    const named = new Set();
    for (const p of f.page) {
      const w = await wikitext(p); if (!w) throw new Error("Wikipedia page is missing: " + p);
      const rows = [...w.matchAll(/\{\{\s*sortname\s*\|([^|}]+)\|([^|}]+)(?:\|([^|}=]*))?/gi)].map(m => (m[3] && m[3].trim()) || `${m[1].trim()} ${m[2].trim()}`);
      for (const t of (await canonicalTitles([...new Set([...links(w), ...rows])])).values()) named.add(t);
    }
    keep(named);
  }
  if (f.college) keep(await playedCollege());
  let titles = [...(set || [])].filter(t => !/^(List of|Category:|Template:)/.test(t));
  if (f.name) titles = titles.filter(t => f.name(t.replace(/\s*\(.*\)$/, "")));
  if (!f.honours) return titles.map(title => ({ title, aka: [], sure: true }));
  const text = await wikitexts(titles);
  const got = titles.filter(t => text.has(t));
  if (got.length < titles.length * 0.98) throw new Error(`only ${got.length} of ${titles.length} articles could be read`);
  return got.filter(t => meetsHonours(text.get(t), f.honours) === true).map(title => ({ title, aka: [], sure: true }));
}

/* Other names an article goes by, from its redirects ("Highbury", "Upton Park"): for clubs, stadiums and other things,
   where players often type a name that isn't the title. Map(title -> [names]) */
export async function redirectNames(titles) {
  const out = new Map();
  for (let i = 0; i < titles.length; i += 50) {
    let cont = "";
    do {
      const j = await wp(`action=query&prop=redirects&rdprop=title&rdnamespace=0&rdlimit=500&titles=${encodeURIComponent(titles.slice(i, i + 50).join("|"))}${cont}`);
      for (const p of (j.query && j.query.pages) || []) for (const r of p.redirects || []) (out.get(p.title) || out.set(p.title, []).get(p.title)).push(r.title);
      cont = j.continue ? "&" + Object.entries(j.continue).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&") : "";
    } while (cont);
  }
  return out;
}
/* which redirects are worth accepting: short, plain names (no "History of …", years, lists or disambiguators) */
export const usefulRedirect = t => t.length >= 3 && t.length <= 32 && !/[(),/:]|\b(history|list|season|supporters|women|ladies|reserves|academy|under|records?|kit|badge|crest|rivalry|statistics|redevelopment|fire|disaster|station)\b|\b(19|20)\d\d\b/i.test(t);
