/* A draft can be weeks old by the time it gets a day, and was often built from older data. Before it is scheduled, its answers are
   compared with the football database once more: answers the database knows to be wrong go out, players it is sure of come in,
   with their tier. No Claude calls. Left alone: prompts Yugo reviewed, bank prompts (their facts aren't in the database), and
   every prompt when the database couldn't be read this time. */
import { refdb, buildRows, fetchViews, rowsFromDb, toDbRow, activeSince, playsAt, uniqueAliases, doubtUnsure, titleNames, assocFactor, norm } from "./engine.mjs";
import { funAnswers } from "./catalog.mjs";
import { runRecipe } from "./recipes.mjs";

const TEAMS = { club_players: p => [p.a.id], two_clubs: p => [p.a.id, p.b.id], nation_position: p => [p.a.id] };

/* Claude's estimate (l) is missing for a player who comes in now, which would make anybody the rarest answer:
   he gets the middle estimate of the five answers closest to him in fame */
export function fillEstimates(rows) {
  const rated = rows.filter(r => r.l != null); if (rated.length < 5) return;
  const fame = r => 0.35 * Math.log(Math.max(1, r.pv || 1)) + Math.log((r.sl || 0) + 1);
  for (const r of rows) if (r.l == null && r.fresh) r.l = rated.map(x => [Math.abs(fame(x) - fame(r)), x.l]).sort((a, b) => a[0] - b[0]).slice(0, 5).map(x => x[1]).sort((a, b) => a - b)[2];
}

/* Changes `row` in place. Returns { used, added: [names], removed: [names] }. */
export async function recheck(row, { build = buildRows, views = fetchViews } = {}) {
  const db = refdb(), m = row.meta || {}, auto = m.auto || {}, p = row.params || {};
  if (!db || !db.football || !m.rows || !m.rows.length || auto.reviewed || auto.family === "bank") return { used: false };
  const rows = rowsFromDb(row), before = new Map(rows.map(r => [r.qid, r.name])), era = p.era || 0;
  const row_ = (key, q) => (db.teams[key] || []).find(r => r[0] === q);
  let want = null, keep = null, wrong = () => false, teams = [], sure = null;
  if (TEAMS[row.template]) {
    teams = TEAMS[row.template](p); if (!teams.every(k => db.teams[k])) return { used: false };
    const maps = teams.map(k => new Map(db.teams[k].map(r => [r[0], r])));
    const inEra = r => !era || activeSince(r, era, +db.born[r[0]] || null);
    want = new Set([...maps[0].keys()].filter(q => maps.every(x => { const r = x.get(q); return r && r[8] && inEra(r); }) && (!p.pos || playsAt(q, p.pos))));
    /* surely before the prompt's years */
    wrong = q => maps.some(x => { const r = x.get(q); return !!r && (r[8] === 0 || (!!era && r[8] === 1 && r[7] != null && r[7] < era - 1)); });
    sure = q => maps.every(x => (x.get(q) || [])[9]) && (!p.pos || playsAt(q, p.pos, true));
  } else if (row.template === "managers") {
    const list = db.managers[p.a.id]; if (!list) return { used: false };
    const ok = new Set(list.filter(x => x[4]).map(x => x[0])); want = ok; sure = q => ok.has(q);
  } else if (p.recipe) {
    const x = runRecipe(p.recipe); if (x.error || p.recipe.nationality) return { used: false };   /* nationality is asked of Wikidata when it is built */
    want = x.qids;
  } else if (p.fun) {
    const f = await funAnswers(p.fun, era); if (!f) return { used: false };
    want = f.qids; keep = f.keep; if (f.team) { teams = [f.team]; wrong = q => { const r = row_(f.team, q); return !!r && (r[8] === 0 || (r[8] === 1 && !!f.off && f.off(r))); }; }
  } else return { used: false };

  const kept = rows.filter(r => !(r.qid && wrong(r.qid))), have = new Set(kept.map(r => r.qid)), names = new Set(kept.map(r => norm(r.name)));
  const miss = [...want].filter(q => !have.has(q)), fresh = [];
  if (miss.length) {
    const got = await build("__CORE__VALUES ?item { " + miss.map(q => "wd:" + q).join(" ") + " }__POST__", [], { views: false });
    titleNames(got.filter(r => r.article));
    for (const r of got) if (!names.has(norm(r.name)) && (!keep || keep(r))) { names.add(norm(r.name)); r.fresh = true; fresh.push(r); }
    await views(fresh);
    for (const r of fresh) {
      if (r.pv == null) r.pv = 30 * r.sl * r.sl;
      const games = teams.map(k => (row_(k, r.qid) || [])[3] || 0);
      if (games.length && Math.min(...games) > 0) { r.apps = Math.min(...games); r.assoc = assocFactor(r.apps); }
    }
  }
  const all = [...kept, ...fresh];
  if (sure) for (const r of all) r.c = sure(r.qid) ? "both" : "wd"; else if (teams.length) doubtUnsure(all, teams[0]);
  uniqueAliases(all); fillEstimates(all);
  const done = toDbRow({ id: row.id, q: row.q, hint: row.hint, template: row.template, params: p, rows: all, people: true });
  row.answers = done.answers; row.meta = { ...m, rows: done.meta.rows, model: done.meta.model };
  /* an Olímpico the database isn't sure about is checked again */
  const star = all.find(r => r.star);
  if (star && (star.c === "wd" || star.c === "unsure")) row.meta.starCheck = null;
  const left = new Set(all.map(r => r.qid));
  return { used: true, added: fresh.map(r => r.name), removed: [...before].filter(([q]) => q && !left.has(q)).map(x => x[1]) };
}
