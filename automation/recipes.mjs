/* Prompts Claude writes itself. Claude only writes the question and a recipe; the answers always come from the data:
   the reference database (club and national-team spells with years and appearances, Transfermarkt league play since 2012,
   birth years) plus Wikidata for position and nationality. Each one then goes through the same checks as every other prompt
   (300-answer cap, enough household names, Claude's wrong/missing review, difficulty and fun rating). */
import { createHash } from "node:crypto";
import { refdb, activeSince, playsAt, IS_PLAYER, NOT_WOMEN } from "./engine.mjs";
import { CLUB_LIST, NATIONS_LIST } from "./catalog.mjs";
import { ask, AUDIENCE, MODELS } from "./ai.mjs";

export const POSITION_QID = { goalkeeper: "Q201330", defender: "Q336286", midfielder: "Q193592", forward: "Q280658" };
/* nationalities Claude may use (Wikidata ids; "country for sport" or citizenship) */
export const NATIONALITY = { Brazil: "Q155", Argentina: "Q414", England: "Q21", France: "Q142", Germany: "Q183", Spain: "Q29", Italy: "Q38", Netherlands: "Q55",
  Portugal: "Q45", "United States": "Q30", Mexico: "Q96", Belgium: "Q31", Croatia: "Q224", Uruguay: "Q77", Colombia: "Q739", Scotland: "Q22", Wales: "Q25",
  Ireland: "Q27", Nigeria: "Q1033", Senegal: "Q1041", Ghana: "Q117", "Ivory Coast": "Q1008", Cameroon: "Q1009", Morocco: "Q1028", Egypt: "Q79", Algeria: "Q262",
  Japan: "Q17", "South Korea": "Q884", Australia: "Q408", Canada: "Q16", Norway: "Q20", Sweden: "Q34", Denmark: "Q35", Poland: "Q36", Switzerland: "Q39",
  Austria: "Q40", Turkey: "Q43", Serbia: "Q403", Chile: "Q298", Jamaica: "Q766" };
export const LEAGUE_CODES = { "Premier League": "GB1", "La Liga": "ES1", "Serie A": "IT1", Bundesliga: "L1", "Ligue 1": "FR1", Eredivisie: "NL1", "Primeira Liga": "PO1", MLS: "MLS1" };

/* turn a recipe into Wikidata ids (plus appearances per player for the rarity's "how tied to the club" factor) */
export function runRecipe(r) {
  const db = refdb(); if (!db) return { error: "no reference database" };
  const Y = [1990, 2000, 2010, 2016, 2020].includes(+r.since) ? +r.since : 1990;
  const born = db.born || {};
  let set = null; const apps = new Map();
  const teams = (r.teams || []).map(name => CLUB_LIST.find(c => c.name.toLowerCase() === String(name).toLowerCase()) || NATIONS_LIST.find(c => c.name.toLowerCase() === String(name).toLowerCase()));
  if (teams.some(t => !t)) return { error: "unknown team in " + JSON.stringify(r.teams) };
  const sets = teams.map(t => {
    const s = new Set();
    for (const m of db.teams[t.id] || []) {
      if (!m[8] || !activeSince(m, Y, +born[m[0]] || null)) continue;
      const a = Math.max(m[3] || 0, m[5] || 0);
      if (r.minApps && a < r.minApps) continue;
      if (r.minGoals && (m[4] || 0) < r.minGoals) continue;
      s.add(m[0]); apps.set(m[0], Math.min(apps.get(m[0]) ?? Infinity, a || 0));
    }
    return s;
  });
  if (sets.length) set = r.match === "any" ? new Set(sets.flatMap(s => [...s])) : sets.reduce((a, b) => new Set([...a].filter(x => b.has(x))));
  for (const name of r.leagues || []) {
    const L = db.leagues && db.leagues[LEAGUE_CODES[name]]; if (!L) return { error: "unknown league " + name };
    const s = new Set(Object.keys(L.players).filter(q => +L.players[q][2] >= Math.max(Y, 2012)));
    set = set ? new Set([...set].filter(x => s.has(x))) : s;
  }
  if (!set) return { error: "a recipe needs at least one team or league" };
  if (r.bornFrom) set = new Set([...set].filter(q => +born[q] >= +r.bornFrom));
  const post = [IS_PLAYER, NOT_WOMEN];
  if (r.position) { const p = POSITION_QID[String(r.position).toLowerCase()]; if (!p) return { error: "unknown position" };
    if (db.positions) set = new Set([...set].filter(q => playsAt(q, p))); else post.push(`?item p:P413/ps:P413 ?pp . ?pp wdt:P279* wd:${p} .`); }
  if (r.nationality) { const n = NATIONALITY[r.nationality]; if (!n) return { error: "unknown nationality " + r.nationality }; post.push(`{ ?item wdt:P1532 wd:${n} } UNION { ?item wdt:P27 wd:${n} }`); }
  return { qids: set, apps, post: post.join("\n  "), Y };
}

/* a recipe as a catalog idea */
export function recipeIdea(r) {
  const key = "ai:" + createHash("sha1").update(JSON.stringify([r.teams, r.match, r.since, r.position, r.nationality, r.leagues, r.minApps, r.minGoals, r.bornFrom])).digest("hex").slice(0, 10);
  const kind = "ai-" + (r.leagues && r.leagues.length ? "league" : r.nationality ? "nationality" : r.position ? "position" : (r.teams || []).length > 1 ? "teams" : "team");
  return { family: "fun", kind, key, ai: true, recipe: r, make: async () => ({
    id: key.replace(":", "-"), ents: [], q: r.q, hint: r.hint || "", tpl: "fun", params: { tpl: "custom", recipe: r }, people: true, min: 10, minKnown: 6, minStars: 4,
    prepare: async spec => {
      const x = runRecipe(r); if (x.error) return x.error;
      if (x.qids.size < 10) return `recipe gives only ${x.qids.size} players`;
      spec.cond = spec.params.cond = "__CORE__VALUES ?item { " + [...x.qids].map(q => "wd:" + q).join(" ") + " }__POST__" + x.post;
      spec.params.era = x.Y; spec.source = x.qids.size;
      spec.annotate = rows => { if ((r.teams || []).length) for (const row of rows) { const a = x.apps.get(row.qid); if (a > 0) row.apps = a; } };
      return null;
    } }) };
}

/* Claude writes new prompts. recent: questions from the last two weeks. Returns recipes (checked again when built). */
export async function writePrompts(recent, n = 8) {
  const j = await ask(MODELS.ideas, `${AUDIENCE}

You write new daily prompts. Every prompt is answered from a database, so you describe the answer set with a recipe:
{ "q": question shown to players, "hint": one short line,
  "teams": names from the lists below (players who played for them), "match": "all" (every team) or "any",
  "since": 1990, 2000, 2010, 2016 or 2020 (spells in that year or later; say it in the question),
  "position": "goalkeeper" | "defender" | "midfielder" | "forward" | null,
  "nationality": one of the nationalities below or null,
  "leagues": league names below the player has played in since 2012 (all of them), e.g. ["Premier League", "Serie A"],
  "minApps": number or null, "minGoals": number or null, "bornFrom": year or null }

Clubs: ${CLUB_LIST.map(c => c.name).join(", ")}
National teams: ${NATIONS_LIST.map(c => c.name).join(", ")}
Nationalities: ${Object.keys(NATIONALITY).join(", ")}
Leagues: ${Object.keys(LEAGUE_CODES).join(", ")}

Good prompts are fun, specific and answerable: most fans should get one within a minute, with plenty of obscure answers for the rarity
tiers (aim for roughly 30-250 correct answers). Examples of the style: "Name a Brazilian who has played for Real Madrid since 2000",
"Name a goalkeeper who has played for Chelsea since 2000", "Name a player who has played in both the Premier League and Serie A and
for Inter Milan", "Name a French player who has played for Arsenal since 1990". The question must match the recipe exactly.
Avoid repeating these recent prompts:
${recent.map(q => "- " + q).join("\n")}

Write ${n} varied prompts. Reply with ONLY a JSON object: {"prompts": [ {recipe}, ... ]}`, 2500, "write prompts");
  return j && Array.isArray(j.prompts) ? j.prompts.filter(r => r && typeof r.q === "string" && r.q.length > 10).slice(0, n) : [];
}
