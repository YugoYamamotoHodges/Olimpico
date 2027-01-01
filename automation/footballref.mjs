/* The football database as the autopilot's reference.

   The weekly lists (automation/refdb) know 39 clubs and 16 countries from three sources. The football database
   (automation/footballdb, in its own private Supabase project) knows the same teams better: who really played, in which years,
   how often, in which positions, which leagues, and who managed whom. This script asks it for those teams and writes the
   answers into the weekly file, in the same format, so everything that reads the file uses the better data:

     node footballref.mjs refdb.json

   Env: FOOTBALL_DATABASE_URL (a GitHub secret). Without it, or when the database doesn't answer, the weekly lists stay as
   they are and the autopilot works as it did before. Nothing but counts is printed: the repo and its logs are public, and
   psql's own messages would name the server.

   A team's rows: [qid, name, sources, games, league goals, null, first year, last year, state, sure]
     state  1 = played for them · 0 = never did (youth team, unused squad player, mistake) · null = no source says
     sure   1 = two independent records agree and one of them lists his matches: good enough for an Olímpico */
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { CLUB_LIST, NATIONS_LIST } from "./catalog.mjs";
import { LEAGUE_CODES } from "./recipes.mjs";

const num = qid => { const m = /^Q(\d+)$/.exec(qid); if (!m) throw new Error("not a Wikidata id: " + qid); return m[1]; };
const code = c => { if (!/^[A-Z0-9]+$/.test(c)) throw new Error("not a league code: " + c); return `'${c}'`; };

/* one query, one JSON answer. A second position only Wikidata gives is left out: it is often loose about those. */
export function query(clubs = CLUB_LIST, nations = NATIONS_LIST, leagues = Object.values(LEAGUE_CODES)) {
  return `
WITH team AS (
  SELECT 'Q' || team_id AS key, team_id FROM teams WHERE team_type = 'club' AND team_id IN (${clubs.map(c => num(c.id)).join(", ")})
  UNION ALL
  SELECT key, team_id FROM (SELECT DISTINCT ON (country_id) 'Q' || country_id AS key, team_id FROM teams
    WHERE team_type = 'national' AND country_id IN (${nations.map(c => num(c.id)).join(", ")}) ORDER BY country_id, languages DESC, team_id) n
), member AS (
  SELECT t.key, pt.*, p.known_as FROM team t JOIN player_teams pt USING (team_id) JOIN players p USING (player_id)
), league AS (
  SELECT c.transfermarkt_id AS code, l.player_id, min(l.first_season) AS a, max(l.last_season) AS b, max(l.appearances) AS n
  FROM competitions c JOIN player_leagues l ON l.league_id = c.competition_id
  WHERE c.kind = 'league' AND c.transfermarkt_id IN (${leagues.map(code).join(", ")}) AND l.certain AND coalesce(l.level, 1) = 1
  GROUP BY 1, 2
), person AS (
  SELECT player_id FROM member UNION SELECT player_id FROM league
)
SELECT json_build_object(
  'built', (SELECT left(value, 10) FROM build_info WHERE key = 'wikipedia_version'),
  'teams', (SELECT json_object_agg(key, rows) FROM (SELECT key, json_agg(json_build_array('Q' || player_id, known_as, sources,
      greatest(league_appearances, all_appearances), league_goals, first_year, last_year, is_current, has_played, confirmed)) AS rows FROM member GROUP BY key) x),
  'leagues', (SELECT json_object_agg(code, players) FROM (SELECT code, json_object_agg('Q' || player_id, json_build_array(n, a, b)) AS players FROM league GROUP BY code) x),
  'born', (SELECT json_object_agg('Q' || player_id, extract(year FROM date_of_birth)::int) FROM person JOIN players USING (player_id) WHERE date_of_birth IS NOT NULL),
  'positions', (SELECT json_object_agg('Q' || player_id, x) FROM (SELECT player_id, string_agg(left(position, 1), '' ORDER BY rank, position) AS x
      FROM person JOIN player_positions USING (player_id) WHERE rank = 1 OR player_positions.sources <> 'D' GROUP BY player_id) y),
  'managers', (SELECT json_object_agg(key, rows) FROM (SELECT key, json_agg(json_build_array('Q' || manager_id, known_as, first, last, sure)) AS rows FROM (
      SELECT t.key, s.manager_id, m.known_as, min(extract(year FROM s.start_date))::int AS first, max(extract(year FROM s.end_date))::int AS last, bool_or(s.confirmed) AS sure
      FROM team t JOIN manager_spells s USING (team_id) JOIN managers m USING (manager_id) GROUP BY 1, 2, 3) x GROUP BY key) y)
)`;
}

/* ask the database; throws without saying why (the reason would name the server) */
export function ask(url, sql = query()) {
  const r = spawnSync("psql", [url, "--no-psqlrc", "-At", "-v", "ON_ERROR_STOP=1"], { input: `SET search_path TO football;\n${sql};\n`, encoding: "utf8", maxBuffer: 2 ** 28,
    timeout: 120e3, env: { ...process.env, PGCONNECT_TIMEOUT: "20", PGOPTIONS: "", PGCLIENTENCODING: "UTF8" } });
  if (r.error || r.status !== 0) throw new Error("the football database doesn't answer");
  return JSON.parse(r.stdout.slice(r.stdout.indexOf("{")));
}

/* the database's answer as rows of the reference file */
export function teamRows(rows, year = new Date().getFullYear()) {
  return rows.map(([qid, name, sources, games, goals, first, last, current, played, confirmed]) => [qid, name, [...sources].join(","), games, goals, null,
    first, last ?? (current ? year : null), played == null ? null : +played, +(!!played && !!confirmed && /[SLT]/.test(sources))]);
}

/* Put the database's lists into the weekly file. The weekly lists are newer (the database is as old as its Wikipedia dump),
   so they keep a say about the months since. */
export function merge(weekly, fb, year) {
  const since = +fb.built.slice(0, 4), out = { ...weekly, teams: { ...weekly.teams }, football: fb.built };
  for (const [key, raw] of Object.entries(fb.teams || {})) {
    const old = new Map(((weekly.teams || {})[key] || []).filter(r => r[0]).map(r => [r[0], r]));
    const rows = teamRows(raw, year);
    for (const r of rows) {
      const w = old.get(r[0]); old.delete(r[0]);
      if (!w) continue;
      if (r[8] === null && w[8] === 0) r[8] = 0;
      /* in the squad without a game when the database was made: he may have played since */
      if (r[8] === 0 && w[8] === 1 && (r[7] == null || r[7] >= since)) r[8] = null;
    }
    /* people the database doesn't have at this team: new signings count, the others are neither added nor removed */
    for (const w of old.values()) rows.push([...w.slice(0, 8), w[8] === 0 ? 0 : w[6] >= since ? 1 : null, 0]);
    out.teams[key] = rows;
  }
  for (const [c, players] of Object.entries(fb.leagues || {})) {
    const was = ((weekly.leagues || {})[c] || {}).players || {}, now = { ...players };
    for (const [q, x] of Object.entries(was)) now[q] = now[q] ? [Math.max(now[q][0] || 0, x[0] || 0), Math.min(now[q][1], +x[1]), Math.max(now[q][2], +x[2])] : x;
    (out.leagues ||= {}); out.leagues = { ...out.leagues, [c]: { name: c, ...((weekly.leagues || {})[c] || {}), players: now } };
  }
  out.born = { ...(weekly.born || {}), ...(fb.born || {}) };
  out.positions = fb.positions || {};
  out.managers = fb.managers || {};
  return out;
}

/* a reply that misses teams or players is worse than last week's list */
export function complete(fb, keys = [...CLUB_LIST, ...NATIONS_LIST].map(c => c.id)) {
  return !!fb && !!fb.built && keys.every(k => ((fb.teams || {})[k] || []).filter(r => r[8]).length >= 50);
}

async function main(file) {
  const url = process.env.FOOTBALL_DATABASE_URL;
  if (!url) { console.log("FOOTBALL_DATABASE_URL isn't set: the weekly lists are used as they are."); return; }
  let fb;
  try { fb = ask(url); if (!complete(fb)) throw new Error("the football database's answer is incomplete"); }
  catch (e) { console.log(`::warning::${/football database/.test(e.message) ? e.message : "the football database's answer can't be read"}: the weekly lists are used as they are.`); return; }
  const weekly = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : { teams: {} };
  const all = merge(weekly, fb);
  writeFileSync(file, JSON.stringify(all));
  console.log(`football database read: ${Object.keys(fb.teams).length} teams, ${Object.values(fb.teams).reduce((n, r) => n + r.length, 0)} spells, ${Object.keys(fb.leagues || {}).length} leagues, ${Object.values(fb.managers || {}).reduce((n, r) => n + r.length, 0)} managers`);
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main(process.argv[2]);
