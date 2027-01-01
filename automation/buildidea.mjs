/* Builds one prompt idea into a checked answer list. Shared by the autopilot (fill.mjs) and test runs.

   data (Wikidata / Wikipedia / reference database) → names tidied → reference-database check → era (1990 at the earliest)
   chosen so the list has at most CAP answers → Claude's review (wrong / missing answers) → Claude's share estimates → difficulty check.
   Returns { ok, answers, diff } or { ok: false, reason, skipDays }. */
import { norm, cleanLabel, assocFactor, buildRows, fetchViews, difficulty, crossCheck, titleNames, clubNames, reconcile, refdbTeam, eraFilter, CAP, ERAS, refdb, activeSince, playsAt, checkManagers, doubtUnsure } from "./engine.mjs";
import { review, recall, findItems } from "./ai.mjs";
import { wikipediaSays, titleOf } from "./wiki.mjs";

function chooseEra(rows, s) {
  const e = s.era;
  const options = e.born ? e.born : ERAS;
  for (const Y of options) {
    const f = e.born ? rows.filter(r => r.born != null && r.born >= Y) : eraFilter(rows, e.teams, Y);
    if (f.length <= CAP) return f.length >= s.min ? { rows: f, Y } : { short: f.length, Y };
  }
  return null;
}

export async function buildIdea(s, log = console.log) {
  const t0 = Date.now();
  if (s.precheck) { const why = await s.precheck(); if (why) return { ok: false, reason: why, skipDays: 90 }; }
  if (s.prepare) { const why = await s.prepare(s); if (why) return { ok: false, reason: why, skipDays: 30 }; }
  /* page views are fetched once, for the final list only (a club can have 1,500 players before the era cut) */
  let answers = await buildRows(s.cond, s.apps || [], { views: false });
  if (s.nameFromTitle) titleNames(answers);
  else if (!s.clubNames && s.people !== false) {
    /* names as English Wikipedia has them (Wikidata labels can be vandalised, e.g. "Marc Hagit Cucurella"); the old label
       stays as an accepted spelling. Skipped where two answers would end up with the same name. */
    const count = new Map();
    for (const r of answers) { const k = norm(cleanLabel(titleOf(r.article) || r.name)); count.set(k, (count.get(k) || 0) + 1); }
    titleNames(answers.filter(r => r.article && count.get(norm(cleanLabel(titleOf(r.article)))) === 1));
  }
  if (s.clubNames) clubNames(answers);
  if (s.keep) answers = answers.filter(s.keep);
  if (s.annotate) { s.annotate(answers); for (const r of answers) if (r.apps > 0) r.assoc = assocFactor(r.apps); }

  /* a position prompt: the football database knows everybody's positions, so it can add players too (Wikidata lists most
     wingers as midfielders only); the weekly lists don't have positions and only remove */
  const pos = s.params && s.params.pos, canAdd = !!(pos && (refdb() || {}).positions);
  const rk = s.refdbTeams && refdbTeam(s.refdbTeams[0]) ? await reconcile(answers, s.refdbTeams, { add: s.refdbAdd !== false || canAdd, only: canAdd ? q => playsAt(q, pos) : null, views: false }) : { used: false };
  /* the Olímpico of a position prompt has to be known for that position */
  if (canAdd && rk.used) for (const r of answers) if (r.c === "both" && !playsAt(r.qid, pos, true)) r.c = "wd";
  if (rk.used) log(`  reference database ${s.id}: dropped ${rk.dropped} flagged · added ${rk.added} · ${rk.both} confirmed by 2+ sources`);
  else if (s.cross) {
    try { const x = await s.cross(); const cr = await crossCheck(answers, x.cats, { extras: x.extras !== false }); if (cr.checked) log(`  cross-check ${s.id}: ${cr.both} on both · ${cr.wd} Wikidata only · ${cr.added} added`); }
    catch (e) { log(`  cross-check ${s.id} failed: ${e.message}`); }
  }

  if (s.funTeam) doubtUnsure(answers, s.funTeam);
  if (s.tpl === "managers") { const m = await checkManagers(answers, s.params.a.id); if (m.used) log(`  football database ${s.id}: added ${m.added} managers · ${m.both} of ${answers.length} confirmed`); }

  /* era and cap */
  if (s.era) {
    const pick = chooseEra(answers, s);
    if (!pick) return { ok: false, reason: `over ${CAP} answers even in the latest era (${answers.length} in all)`, skipDays: 120 };
    if (pick.short != null) return { ok: false, reason: `only ${pick.short} answers from ${pick.Y} on`, skipDays: 60 };
    /* the year only goes in the question when it actually cuts someone (Inter Miami since 1990 = all of Inter Miami) */
    if (pick.rows.length < answers.length) { s.q = s.era.q(pick.Y); s.hint = s.era.hint(pick.Y); s.params = { ...s.params, era: pick.Y }; }
    answers = pick.rows;
  } else if (answers.length > CAP) return { ok: false, reason: `${answers.length} answers, over the ${CAP} cap`, skipDays: 120 };
  if (answers.length < s.min) return { ok: false, reason: `only ${answers.length} answers`, skipDays: 60 };
  await fetchViews(answers.filter(r => r.pv == null));
  for (const r of answers) if (r.pv == null) r.pv = 30 * r.sl * r.sl;
  /* playable: enough household names (250k+ English Wikipedia views a year) that most fans have a way in */
  const stars = answers.filter(r => r.pv >= 250000).length;
  if (stars < (s.minStars ?? 4)) return { ok: false, reason: `only ${stars} household-name answers (needs ${s.minStars ?? 4})`, skipDays: 90 };

  /* Claude's review: drop answers it's sure are wrong (unless two sources back them), add well-known missing ones that check out */
  const rv = await review(s.q, s.hint, answers);
  if (rv) {
    /* Claude can be wrong too (it flagged Daley Blind, born 1990, as outside "born 1990 or later"): it only removes answers that
       just one source backs in a team prompt */
    const drop = new Set(rv.wrong.filter(r => r.c === "wd" && !r.star));
    /* (its flags on other answers were too often wrong in testing, e.g. Ianis Hagi and Martin Ødegaard for "father was a pro", so they're ignored) */
    if (drop.size) answers = answers.filter(r => !drop.has(r));
    let added = [];
    const have = new Set(answers.map(r => r.qid));
    const ids = (await findItems(rv.missing)).filter(q => !have.has(q));
    if (ids.length) {
      /* the same query, limited to the suggested items: they only count if they meet every condition the others met */
      /* relationships Wikidata often lacks (father, brother) are checked against the looser base conditions instead */
      const core = s.aiBase ? [s.aiBase, s.aiBasePost || ""] : s.cond.startsWith("__CORE__") ? s.cond.slice(8).split("__POST__") : [s.cond, ""];
      let extra = await buildRows(`__CORE__VALUES ?item { ${ids.map(q => "wd:" + q).join(" ")} }\n  ${core[0]}__POST__${core[1] || ""}`, s.apps || []).catch(() => []);
      if (s.refdbTeams && refdb()) {   /* team prompts: the reference database must agree they played there (in the era) */
        const Y = s.params.era || 0;
        extra = extra.filter(r => s.refdbTeams.every(k => (refdb().teams[k] || []).some(m => m[0] === r.qid && m[8] && (!Y || activeSince(m, Y, r.born)))));
      }
      if (s.era && s.era.born) extra = extra.filter(r => r.born != null && r.born >= s.params.era);
      if (s.keep) extra = extra.filter(s.keep);
      /* family facts need a second source: the player's own Wikipedia article has to say it */
      if (s.aiVerify && extra.length) { const ok = await wikipediaSays(extra.map(r => titleOf(r.article)), s.aiVerify); extra = extra.filter(r => ok.has(titleOf(r.article))); }
      for (const r of extra) { r.c = "ai"; answers.push(r); }
      added = extra.map(r => r.name);
    }
    if (rv.difficulty != null && (rv.difficulty >= 8 || (rv.fun != null && rv.fun <= 3))) {
      log(`  AI review ${s.id}: difficulty ${rv.difficulty}, fun ${rv.fun}: skipped as too hard or dull`);
      return { ok: false, reason: `Claude: difficulty ${rv.difficulty}/10, fun ${rv.fun}/10`, skipDays: 120 };
    }
    s.rating = { difficulty: rv.difficulty, fun: rv.fun };
    log(`  AI review ${s.id}: difficulty ${rv.difficulty} fun ${rv.fun} · removed ${drop.size}${drop.size ? ` (${[...drop].slice(0, 5).map(r => r.name).join(", ")})` : ""} · suggested ${rv.missing.length} missing · added ${added.length}${added.length ? ` (${added.slice(0, 6).join(", ")})` : ""}`);
  }
  const rc = await recall(s.q, answers);
  if (rc.used) log(`  AI rarity ${s.id}: rated ${rc.rated} answers`);

  const diff = difficulty(answers);
  const secs = ((Date.now() - t0) / 1000).toFixed(0);
  log(`  built ${s.id}: ${answers.length} answers · well known ${diff.known} · ${secs}s · top: ${diff.top5.join(", ")}`);
  if (answers.length < s.min) return { ok: false, reason: `only ${answers.length} answers (${secs}s)`, skipDays: 60 };
  if (diff.known < s.minKnown) return { ok: false, reason: `too obscure: ${diff.known} well-known of ${answers.length} (${secs}s)`, skipDays: 60 };
  return { ok: true, answers, diff, secs };
}
