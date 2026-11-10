/* One-off tidy of prompts already on the schedule (days after today only; nothing already played changes):
   1. prompt types that were retired as too obscure (birthdays, birthplaces, politicians, actors, cricketers, knights)
      come off the schedule; the next autopilot run fills the gaps with new prompts.
   2. every other scheduled prompt with answer data gets its tiers redone with the fitted rarity model.
      Stars (Olímpico picks) and tiers you set by hand are kept. */
import { rowsFromDb, tierRows, modelFor, pickOlimpico, norm, reconcile, refdbTeam, toDbRow, eraFilter } from "./engine.mjs";
import { etToday } from "./plan.mjs";
export const RETIRED = /^fun-(politician|actor|cricketer|knight|bday-|born-)/;
export async function maint(sb, { DRY, say }) {
  const today = etToday();
  const { data, error } = await sb.from("prompts").select("*").eq("status", "approved").gt("day", today).order("day");
  if (error) throw new Error("Supabase: " + error.message);
  say(`\n## Tidying ${data.length} scheduled prompts after ${today}${DRY ? " (dry run)" : ""}`);
  for (const row of data) {
    if (RETIRED.test(row.id)) {
      row.status = "cut"; row.day = null; row.slot = null;
      if (row.meta) { delete row.meta.plan; row.meta.auto = { ...(row.meta.auto || {}), retired: new Date().toISOString() }; }
      row.updated_at = new Date().toISOString();
      if (!DRY) { const { error: e } = await sb.from("prompts").upsert(row); if (e) throw new Error(e.message); }
      say(`- removed (retired type): ${row.q}`);
      continue;
    }
    /* one answer per name (see mergeSameName): keep the most common tier, every spelling, any star */
    let dups = 0;
    { const seen = new Map(), out = [];
      for (const a of row.answers) {
        const k = norm(a[0]), i = seen.get(k);
        if (i == null) { seen.set(k, out.length); out.push(a); continue; }
        dups++;
        const o = out[i], tier = o[1] === 5 || a[1] === 5 ? 5 : Math.min(o[1], a[1]);
        out[i] = [o[0], tier, ...new Set([...o.slice(2), ...a.slice(2)])];
      }
      if (dups) {
        row.answers = out;
        if (row.meta && row.meta.rows) { const s = new Set(), best = new Map();
          for (const x of row.meta.rows) { const k = norm(x.n); const b = best.get(k); if (!b || (x.pv || 0) > (b.pv || 0)) best.set(k, { ...x, s: !!(x.s || (b && b.s)) }); else if (x.s) b.s = true; }
          row.meta.rows = row.meta.rows.filter(x => { const k = norm(x.n); if (s.has(k)) return false; s.add(k); return true; }).map(x => ({ ...best.get(norm(x.n)), n: x.n })); }
      }
    }
    /* reference database: drop flagged answers (academy-only, errors), add confirmed ones Wikidata missed */
    let rec = "";
    const teamKeys = { club_players: [row.params?.a?.id], two_clubs: [row.params?.a?.id, row.params?.b?.id], nation_position: [row.params?.a?.id] }[row.template];
    if (teamKeys && teamKeys.every(k => k && refdbTeam(k)) && row.meta && row.meta.rows) {
      const rs = rowsFromDb(row);
      const r = await reconcile(rs, teamKeys, { add: row.template !== "nation_position" });
      /* year-limited prompts: the database lists every era, so cut back to the prompt's era after adding */
      if (row.params && row.params.era) { const keep = eraFilter(rs, teamKeys, row.params.era); rs.length = 0; rs.push(...keep); }
      if (r.used) {   /* always rewrite: appearances and the "how tied to the club" factor come from the database too */
        const fresh = toDbRow({ id: row.id, q: row.q, hint: row.hint, template: row.template, params: row.params, rows: rs, people: true });
        row.answers = fresh.answers; row.meta.rows = fresh.meta.rows; row.meta.model = fresh.meta.model;
        rec = ` · reference database: −${r.dropped} flagged, +${r.added} added, appearances filled`;
        if (!DRY) { const { error: e } = await sb.from("prompts").update({ answers: row.answers, meta: row.meta, updated_at: new Date().toISOString() }).eq("id", row.id); if (e) throw new Error(e.message); }
      }
    }
    if (!(row.meta && row.meta.rows && row.meta.rows.length)) { if (dups && !DRY) { const { error: e } = await sb.from("prompts").update({ answers: row.answers, updated_at: new Date().toISOString() }).eq("id", row.id); if (e) throw new Error(e.message); } if (dups) say(`- ${row.day} ${row.q}: merged ${dups} same-name duplicates`); continue; }
    const model = row.meta.model || modelFor(row.template, row.params, row.q);
    const rs = rowsFromDb(row);
    const before = [1, 2, 3, 4, 5].map(t => row.answers.filter(a => a[1] === t).length);
    tierRows(rs, model);
    const byName = new Map(rs.map(r => [r.name, r]));
    row.answers = row.answers.map(([n, t, ...al]) => { const r = byName.get(n); return [n, t === 5 ? 5 : r ? r.tier : t, ...al]; });
    row.meta.model = model; delete row.meta.gamma;
    /* autopilot prompts you haven't checked yet: re-pick the Olímpico with the new rule (most findable Scorpion answer) */
    let repick = "";
    if (row.meta.auto && !row.meta.auto.reviewed && !row.meta.rows.some(x => x.t != null)) {
      const old = row.answers.filter(a => a[1] === 5).map(a => a[0]);
      row.answers = row.answers.map(([n, t, ...al]) => [n, t === 5 ? 4 : t, ...al]);
      for (const x of row.meta.rows) x.s = false;
      tierRows(rs, model);
      const tierOf = new Map(rs.map(r => [r.name, r.tier]));
      row.answers = row.answers.map(([n, t, ...al]) => [n, tierOf.get(n) ?? t, ...al]);
      const now = pickOlimpico(row);
      if (now && !old.includes(now)) repick = ` · Olímpico ${old.join(" & ") || "none"} → ${now}`;
    }
    const after = [1, 2, 3, 4, 5].map(t => row.answers.filter(a => a[1] === t).length);
    row.updated_at = new Date().toISOString();
    if (!DRY) { const { error: e } = await sb.from("prompts").update({ answers: row.answers, meta: row.meta, updated_at: row.updated_at }).eq("id", row.id); if (e) throw new Error(e.message); }
    say(`- ${row.day} ${row.q}: tiers ${before.join("/")} → ${after.join("/")}${repick}${dups ? ` · merged ${dups} same-name duplicates` : ""}${rec}`);
  }
}

/* Rework (Nov 2026): take unchecked autopilot prompts scheduled after tomorrow off the schedule when they break the new rules
   (more than CAP answers, or a player prompt built before eras existed). The next planning run refills the days. */
import { CAP } from "./engine.mjs";
import { addDays } from "./plan.mjs";
const ERA_FAMILIES = /^(club-|both-|natpos-|fun-(father|brother|tall|short|singer|league-|college-|letter-|debut-|joined-|apps100-|goals50-|caps50-|intlgoals20-)|award-|won-)/;
export async function rework(sb, { DRY, say }) {
  const after = addDays(etToday(), 1);
  const { data, error } = await sb.from("prompts").select("id,q,day,slot,answers,params,meta").eq("status", "approved").gt("day", after).order("day");
  if (error) throw new Error("Supabase: " + error.message);
  say(`\n## Rework: ${data.length} prompts scheduled after ${after}${DRY ? " (dry run)" : ""}`);
  let cut = 0;
  for (const r of data) {
    const auto = r.meta && r.meta.auto, reviewed = auto && auto.reviewed;
    const big = r.answers.length > CAP, noEra = ERA_FAMILIES.test(r.id) && !(r.params && r.params.era);
    if (!auto || reviewed || !(big || noEra)) continue;
    cut++;
    say(`- ${r.day} cut (${big ? r.answers.length + " answers" : "no era"}): ${r.q}`);
    if (DRY) continue;
    const meta = { ...r.meta, auto: { ...auto, reworked: new Date().toISOString() } }; delete meta.plan;
    const { error: e } = await sb.from("prompts").update({ status: "cut", day: null, slot: null, meta, updated_at: new Date().toISOString() }).eq("id", r.id);
    if (e) throw new Error(e.message);
  }
  say(`${cut} taken off; the next planning run refills those days.`);
}
