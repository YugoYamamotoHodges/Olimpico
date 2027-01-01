/* Olímpico autopilot: keeps the next week of prompts scheduled. You just check them on the Studio's Schedule page.

   Every run:
     1. Schedules any planned drafts from earlier runs (and tidies them: blocked names out, thin award lists cut).
     2. Looks at the next DAYS_AHEAD days. Any day with fewer than 7 prompts gets new ones, built from Wikidata,
        mixed by family, checked for difficulty, never repeated. Each goes straight onto the schedule with the
        Studio's top suggested Olímpico starred. Edit or remove any of them from the Studio's Schedule page.
   With AUTO_APPROVE=false it saves drafts for review instead, and only the night run (MODE=night)
   schedules tomorrow's leftovers so the game never repeats old prompts.

   Env: SUPABASE_SECRET_KEY (required unless DRY_RUN), MODE=plan|night, DRY_RUN=1, DAYS_AHEAD=7, AUTO_APPROVE=true */
import { PUBLIC, pub, saveReport } from "./publiclog.mjs";   /* first: keeps upcoming prompts out of the public log */
import { readFileSync, writeFileSync, appendFileSync, existsSync, mkdirSync } from "node:fs";
import { createClient } from "@supabase/supabase-js";
import { toDbRow, pickOlimpico, starCandidates, setStar, BLOCKED } from "./engine.mjs";
import { buildIdea } from "./buildidea.mjs";
import { allIdeas, pairIdea, honoursIdea, CLUB_NAMES } from "./catalog.mjs";
import { ideas as aiIdeas, available as aiAvailable, spent as aiSpent, keyRejected, claudeOffReason } from "./ai.mjs";
import { confirmStar, STAR_CHECK, offDay } from "./star.mjs";
import { REPLACED } from "./bank.mjs";
import { writePrompts, recipeIdea } from "./recipes.mjs";
import { maint, rework } from "./maint.mjs";
import { recheck } from "./recheck.mjs";
import { describe, fillDay, addDays, etToday, ENT_GAP } from "./plan.mjs";

const SB_URL = process.env.SUPABASE_URL || "https://qoizyuoqcjldpcxpkzdg.supabase.co";
const PUBLIC_KEY = "sb_publishable__Yh21HJ3CDo9IZVygg0kaw_QS4UplPH";
const KEY = process.env.SUPABASE_SECRET_KEY || "";
const DRY = /^(1|true|yes)$/i.test(process.env.DRY_RUN || "");
const MODE = process.env.MODE || "plan";
const DAYS_AHEAD = +(process.env.DAYS_AHEAD || 7);
const AUTO_APPROVE = !/^(0|false|no)$/i.test(process.env.AUTO_APPROVE || "true");
const SKIP_FILE = process.env.SKIP_FILE || new URL("./state/skip.json", import.meta.url).pathname;
const SUMMARY = process.env.GITHUB_STEP_SUMMARY;

if (!KEY && !DRY) {
  const msg = "SUPABASE_SECRET_KEY isn't set yet, so nothing was planned. Add it as a repository secret (see automation/README.md).";
  console.log("::warning::" + msg); if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, msg + "\n");
  process.exit(0);
}
const sb = createClient(SB_URL, KEY || PUBLIC_KEY, { auth: { persistSession: false } });
const out = [];
const say = s => { console.log(s); out.push(s); };

/* End of a run: the public log and the Actions summary get only `publicLines` (status and counts); the full report,
   with prompts and answers, goes to the private "reports" bucket. Without PUBLIC_LOG the full report is shown as before. */
async function finish(publicLines) {
  if (!PUBLIC) { if (SUMMARY) appendFileSync(SUMMARY, out.join("\n") + "\n"); return; }
  for (const l of publicLines) pub(l);
  const path = DRY || !KEY ? null : await saveReport(sb, MODE);
  const where = path ? `Full report (private): Supabase → Storage → reports → ${path}` : "Full report not saved (dry run or no key).";
  pub(where);
  if (SUMMARY) appendFileSync(SUMMARY, [...publicLines, where].join("\n\n") + "\n");
}

/* ---------- database ---------- */
async function loadAll() {
  const all = [];
  for (let from = 0; ; from += 1000) {
    const { data, error } = await sb.from("prompts").select("id,q,status,template,params,day,slot,plan:meta->plan,auto:meta->auto").range(from, from + 999);
    if (error) throw new Error("Supabase: " + error.message);
    all.push(...data); if (data.length < 1000) break;
  }
  return all;
}
async function fullRow(id) {
  const { data, error } = await sb.from("prompts").select("*").eq("id", id).single();
  if (error) throw new Error("Supabase: " + error.message);
  return data;
}
async function write(row) {
  if (DRY) return;
  const { error } = await sb.from("prompts").upsert(row);
  if (error) throw new Error("Supabase write failed: " + error.message);
}

/* an earlier draft meets the football database once more before it gets a day (recheck.mjs); if that fails, it stays as it was */
async function refresh(row) {
  const old = { answers: row.answers, meta: row.meta };
  try {
    const r = await recheck(row);
    if (r.used && r.added.length + r.removed.length) { checkedDrafts++; say(`- football database: ${row.q}: +${r.added.length}${r.added.length ? ` (${r.added.slice(0, 8).join(", ")})` : ""} · −${r.removed.length}${r.removed.length ? ` (${r.removed.slice(0, 8).join(", ")})` : ""}`); }
  } catch (e) { Object.assign(row, old); console.log(`  football database check failed for ${row.id}: ${e.message}`); }
}
let checkedDrafts = 0;

/* ---------- ideas that failed the difficulty check rest for a while before being retried ---------- */
const skip = existsSync(SKIP_FILE) ? JSON.parse(readFileSync(SKIP_FILE, "utf8")) : {};
const today = etToday(), tomorrow = addDays(today, 1);
for (const k of Object.keys(skip)) if (skip[k].until < today) delete skip[k];
mkdirSync(new URL("./state/", import.meta.url).pathname, { recursive: true });
function saveSkip() { if (DRY) return; writeFileSync(SKIP_FILE, JSON.stringify(skip, null, 1)); }


/* Schedule planned drafts for days from..to: tidy them, star an Olímpico if none, keep their planned slot if free. */
async function approvePlanned(from, to, title) {
  const { data, error } = await sb.from("prompts").select("id").eq("status", "draft").gte("meta->plan->>day", from).lte("meta->plan->>day", to);
  if (error) throw new Error("Supabase: " + error.message);
  if (!data.length) return;
  say(`\n## ${title}`);
  const taken = {};
  for (const { id } of data) {
    const row = await fullRow(id), day = row.meta.plan.day;
    /* an event prompt waits for its own day: drop a plan made for another one */
    if (offDay(row)) { row.meta.plan = null; row.updated_at = new Date().toISOString(); await write(row); say(`- waits for its event day: ${row.q}`); continue; }
    if (!taken[day]) { const { data: live } = await sb.from("prompts").select("slot").eq("status", "approved").eq("day", day); taken[day] = new Set((live || []).map(r => r.slot)); }
    /* tidy: drop blocked names; award lists that are too short are missing real winners */
    row.answers = row.answers.filter(a => !BLOCKED.test(a[0]));
    if (row.meta.rows) row.meta.rows = row.meta.rows.filter(x => !BLOCKED.test(x.n));
    if (row.template === "award" && row.answers.length < 15) { row.status = "cut"; row.updated_at = new Date().toISOString(); await write(row); say(`- cut (only ${row.answers.length} winners on Wikidata, real list is longer): ${row.q}`); continue; }
    let slot = row.meta.plan.slot; if (taken[day].has(slot)) { slot = 0; while (taken[day].has(slot)) slot++; }
    if (slot > 6) { say(`- ${day} is full, left as a draft: ${row.q}`); continue; }
    await refresh(row);
    let star; try { star = await confirmStar(row); } catch (e) { say(`- not checked this run (${e.message}), left as a draft: ${row.q}`); continue; }
    if (!star) { say(`- no Olímpico answer could be confirmed, left as a draft: ${row.q}`); continue; }
    row.status = "approved"; row.day = day; row.slot = slot; taken[day].add(slot);
    row.meta.auto = { ...(row.meta.auto || {}), scheduled: new Date().toISOString(), reviewed: false };
    row.updated_at = new Date().toISOString();
    await write(row);
    say(`- ${day}: ${row.q} · Olímpico: ${star}`);
  }
}

async function main() {
  say(`Olímpico autopilot · ${MODE}${AUTO_APPROVE ? " · schedules directly" : " · drafts for review"}${DRY ? " · DRY RUN (nothing saved)" : ""} · today ${today} (Eastern)`);
  if (MODE === "calibrate") { await import("./calibrate.mjs"); await finish([`Olímpico autopilot · calibrate · ${today} · done`]); return; }
  if (MODE === "rework") { await rework(sb, { DRY, say }); await finish([`Olímpico autopilot · rework · ${today} · done`]); return; }
  if (MODE === "maint") { await maint(sb, { DRY, say }); await finish([`Olímpico autopilot · maint · ${today} · done`]); return; }
  const last0 = addDays(today, DAYS_AHEAD);
  /* 1. planned drafts → schedule (all of them when auto-approving; at night, tomorrow's leftovers otherwise) */
  if (AUTO_APPROVE) await approvePlanned(tomorrow, last0, "Scheduled earlier drafts");
  else if (MODE === "night") await approvePlanned(tomorrow, tomorrow, `Auto-approved for ${tomorrow}`);
  const rows = await loadAll();
  const existing = new Set(rows.map(r => r.id));
  const last = last0;

  /* already-scheduled prompts from tomorrow on: confirm (or replace) their Olímpico too */
  const upcoming = rows.filter(r => r.status === "approved" && r.day && r.day >= tomorrow && r.day <= last);
  const checkLines = [];
  for (const r of upcoming) {
    const row = await fullRow(r.id);
    const before = (row.answers.find(a => a[1] === 5) || [])[0] || null;
    if (before && row.meta && row.meta.starCheck && row.meta.starCheck.name === before && (row.meta.starCheck.v || 1) >= STAR_CHECK) continue;
    let after;
    try { after = await confirmStar(row); } catch (e) { checkLines.push(`${row.day} ${row.q}: not checked this run (${e.message}), unchanged`); continue; }
    row.updated_at = new Date().toISOString();
    await write(row);
    checkLines.push(`${row.day} ${row.q}: ${after === before ? `✓ ${after}` : after ? `${before || "none"} → ${after}` : `⚠️ no certain answer, Olímpico removed (was ${before})`}`);
  }
  if (checkLines.length) { say("\n## Olímpico answers checked on scheduled prompts"); for (const l of checkLines) say("- " + l); }

  /* what's already on each day: approved prompts plus planned drafts */
  const placed = [], slots = {};
  const take = (day, slot) => { (slots[day] ||= new Set()).add(slot); };
  for (const r of rows) if (r.status === "approved" && r.day && r.day >= addDays(today, -ENT_GAP) && r.day <= last) { placed.push({ day: r.day, ...describe(r) }); take(r.day, r.slot); }
  const reusable = [];
  for (const r of rows.filter(r => r.status === "draft" && r.plan && r.plan.day)) {
    const { day, slot } = r.plan;
    const bad = day < tomorrow || day > last || (slots[day] && slots[day].has(slot)) || slot > 6;
    if (bad) { if (r.auto) reusable.push(r); continue; } /* stale or bumped by a manual approval: plan it again */
    placed.push({ day, ...describe(r) }); take(day, slot);
  }
  /* take a scheduled prompt off its day and back into the drafts, keeping everything else about it */
  async function unschedule(r) {
    const day = r.day, slot = r.slot;
    if (!DRY) {
      const v = await fullRow(r.id);
      v.status = "draft"; v.day = null; v.slot = null; v.updated_at = new Date().toISOString();
      await write(v);
    }
    Object.assign(r, { status: "draft", day: null, slot: null, plan: null });
    if (slots[day]) slots[day].delete(slot);
    const at = placed.findIndex(x => x.day === day && x.family === describe(r).family);
    if (at >= 0) placed.splice(at, 1);
  }

  /* an event prompt (bank.on) whose day is already full takes the place of one of that day's autopilot prompts
     (never one Yugo reviewed, never a bank prompt); that prompt goes back to the drafts, so the autopilot can use it later */
  const pinned = rows.filter(r => r.status === "draft" && r.auto && r.auto.family === "bank" && r.auto.bank && r.auto.bank.approved && r.auto.bank.on && r.auto.bank.on >= tomorrow && r.auto.bank.on <= last);
  for (const p of pinned) {
    const day = p.auto.bank.on;
    if (!slots[day] || slots[day].size < 7) continue;
    const victim = rows.filter(r => r.status === "approved" && r.day === day && r.auto && !r.auto.reviewed && r.auto.family !== "bank").sort((a, b) => b.slot - a.slot)[0];
    if (!victim) { say(`- ${day}: full of reviewed or bank prompts, so the event prompt can't go in: ${p.q}`); continue; }
    say(`- ${day}: making room for the event prompt "${p.q}": "${victim.q}" goes back to the drafts`);
    await unschedule(victim);
  }

  /* the bank's 4–5 a day applies to days that are already scheduled too: from tomorrow on, as far as approved bank prompts
     go, a day with fewer than 4 sends some of its autopilot template prompts (never reviewed ones) back to the drafts.
     Those are kept and reused on later days, so the Claude spend on them isn't lost. */
  let supply = rows.filter(r => r.status === "draft" && r.auto && r.auto.family === "bank" && r.auto.bank && r.auto.bank.approved && !r.auto.bank.on).length;
  let madeRoom = 0;
  for (let d = tomorrow; d <= last && supply > 0; d = addDays(d, 1)) {
    const onDay = rows.filter(r => r.status === "approved" && r.day === d);
    const want = Math.min(4 - onDay.filter(r => r.auto && r.auto.family === "bank").length, supply);
    if (want <= 0) continue;
    const free = 7 - ((slots[d] && slots[d].size) || 0);
    const victims = onDay.filter(r => r.auto && !r.auto.reviewed && r.auto.family !== "bank").sort((a, b) => b.slot - a.slot).slice(0, Math.max(0, want - free));
    for (const v of victims) await unschedule(v);
    madeRoom += victims.length;
    supply -= want;
  }
  if (madeRoom) say(`- made room for bank prompts: ${madeRoom} template prompts moved back to the drafts (kept for later days)`);

  /* bank drafts only once approved: automatically when Yugo said yes to them in chat, or by hand in the Studio */
  const bankOk = r => !(r.auto && r.auto.family === "bank") || (r.auto.bank && r.auto.bank.approved);
  for (const r of rows.filter(r => r.status === "draft" && r.auto && !r.plan && bankOk(r))) reusable.push(r);

  /* idea pool: every catalog idea that isn't already in the database or resting after a failed check */
  const pool = {};
  for (const r of reusable) (pool[describe(r).family] ||= []).push({ ...describe(r), reuse: r.id, key: "reuse:" + r.id });
  const ideas = allIdeas().filter(i => !skip[i.key] && !REPLACED.has(i.key));   /* the bank asks those itself */
  let resolveFails = 0;
  for (let i = 0; i < ideas.length; i += 6) await Promise.all(ideas.slice(i, i + 6).map(async idea => {
    try { idea.spec = await idea.make(); idea.ents = idea.spec.ents; } catch (e) { idea.dead = true; resolveFails++; console.log(`  can't resolve ${idea.key}: ${e.message}`); }
  }));
  if (process.env.RESOLVE_ONLY) { for (const i of ideas) if (!i.dead) console.log(`${i.key.padEnd(48)} → ${i.spec.id}  "${i.spec.q}"`); return; }
  for (const idea of ideas) if (!idea.dead && !existing.has(idea.spec.id)) (pool[idea.family] ||= []).push(idea);
  say(`Ideas available: ${Object.entries(pool).map(([f, l]) => `${f} ${l.length}`).join(", ")}${resolveFails ? ` (${resolveFails} couldn't be looked up)` : ""}`);

  /* Claude as editor (morning run): picks favourites from a sample of the pool; they go first. New pairs / stars join the pool. */
  if (aiAvailable() && MODE === "plan") {
    const all = Object.values(pool).flat().filter(i => !i.dead && !i.reuse && i.spec);
    const sample = all.sort(() => Math.random() - 0.5).slice(0, 160).map(i => ({ key: i.key, q: i.spec.q }));
    const recent = rows.filter(r => r.status === "approved" && r.day && r.day >= addDays(today, -14) && r.q).map(r => r.q).slice(-30);
    const pick = await aiIdeas(sample, recent, CLUB_NAMES);
    if (pick) {
      const byKey = new Map(all.map(i => [i.key, i]));
      let n = 0; for (const k of pick.pick) { const i = byKey.get(k); if (i) { i.ai = true; n++; } }
      const extra = [];
      for (const [x, y] of pick.pairs) { try { extra.push(pairIdea(x, y)); } catch { /* not one of our clubs */ } }
      for (const s of pick.stars) extra.push(honoursIdea(s));
      for (const i of extra) { if (skip[i.key] || byKey.has(i.key)) continue; try { i.spec = await i.make(); i.ents = i.spec.ents; i.ai = true; if (!existing.has(i.spec.id)) (pool[i.family] ||= []).push(i); } catch { /* skip */ } }
      say(`Claude picked ${n} ideas and suggested ${extra.length} new ones · AI spend this month $${aiSpent().usd.toFixed(2)}`);
    }
    /* Claude writes new prompts as data recipes; they go first in the fun pool (answers still come from the data) */
    const written = await writePrompts(recent, 8);
    let added = 0;
    for (const r of written) { const i = recipeIdea(r); if (skip[i.key] || existing.has(i.key.replace(":", "-"))) continue; try { i.spec = await i.make(); i.ents = []; (pool.fun ||= []).push(i); added++; } catch { /* skip */ } }
    if (written.length) say(`Claude wrote ${written.length} prompts (${added} new): ${written.map(r => "“" + r.q + "”").join(" · ")}`);
  }

  /* build = fetch the answers from Wikidata and check the prompt is fair */
  /* Safety limits, so one broken kind of prompt can't eat the whole run (Nov–Dec 2026: every manager prompt timed out on
     Wikidata, each run spent its full 90 minutes retrying them, nothing new got scheduled, and the Actions minutes ran out):
     - an idea that errors is rested for a few days (remembered between runs) instead of being retried every run
     - after 2 errors in one family this run, the rest of that family waits for the next run
     - after BUDGET_MIN minutes no new builds start, so the run always finishes and saves what it has */
  const BUDGET_MS = (+process.env.BUDGET_MIN || 50) * 60e3, started = Date.now();
  const ERROR_REST_DAYS = 3, famErrors = {};
  async function build(idea) {
    if (Date.now() - started > BUDGET_MS) return { ok: false, reason: "out of time this run", quiet: true };
    if (idea.reuse) {
      const row = await fullRow(idea.reuse);
      await refresh(row);
      let star; try { star = await confirmStar(row); } catch (e) { return { ok: false, reason: e.message }; }
      if (!star) return { ok: false, reason: "no Olímpico answer could be confirmed" };
      return { ok: true, reuse: idea.reuse, row, spec: { ents: idea.ents }, diff: { known: 99 } };
    }
    if ((famErrors[idea.family] || 0) >= 2) return { ok: false, reason: `${idea.family} prompts erroring this run`, quiet: true };
    const s = idea.spec;
    try {
      const r = await buildIdea(s);
      if (!r.ok) { if (r.skipDays) { skip[idea.key] = { until: addDays(today, r.skipDays), why: r.reason }; saveSkip(); } return { ok: false, reason: r.reason }; }
      /* pick and confirm the Olímpico now, so a prompt without a certain one never takes a slot */
      const tmp = toDbRow({ id: s.id, q: s.q, hint: s.hint, template: s.tpl, params: s.params, rows: r.answers, people: s.people !== false });
      let star;
      try { star = await confirmStar(tmp); } catch (e) { return { ok: false, reason: e.message }; }
      if (!star) { skip[idea.key] = { until: addDays(today, 14), why: "no Olímpico answer could be confirmed" }; saveSkip(); return { ok: false, reason: "no Olímpico answer could be confirmed" }; }
      for (const a of r.answers) a.star = a.name === star;
      return { ok: true, spec: s, answers: r.answers, diff: r.diff, secs: r.secs, starCheck: tmp.meta.starCheck };
    } catch (e) {
      famErrors[idea.family] = (famErrors[idea.family] || 0) + 1;
      skip[idea.key] = { until: addDays(today, ERROR_REST_DAYS), why: "error: " + e.message }; saveSkip();
      return { ok: false, reason: "error: " + e.message };
    }
  }

  /* ---------- 1. fill the week ---------- */
  const report = [];
  for (let day = tomorrow; day <= last; day = addDays(day, 1)) {
    const open = 7 - (slots[day] ? slots[day].size : 0);
    if (open <= 0) { report.push([day, "full", []]); continue; }
    const got = await fillDay(day, open, placed, pool, build, { onSkip: (i, why, res) => { if (!(res && res.quiet)) console.log(`  ${day} skip ${i.key}: ${why}`); } });
    /* easiest (most well-known answers) first in the day's running order */
    got.sort((a, b) => b.diff.known - a.diff.known);
    const free = [0, 1, 2, 3, 4, 5, 6].filter(s => !(slots[day] && slots[day].has(s)));
    const lines = [];
    for (const g of got) {
      const slot = free.shift(); take(day, slot);
      if (g.reuse) {
        const row = g.row || await fullRow(g.reuse);
        row.meta = { ...(row.meta || {}), plan: { day, slot } };
        let star = "";
        if (AUTO_APPROVE) { star = pickOlimpico(row); row.status = "approved"; row.day = day; row.slot = slot; row.meta.auto = { ...(row.meta.auto || {}), scheduled: new Date().toISOString() }; }
        row.updated_at = new Date().toISOString();
        await write(row); lines.push(`↺ ${row.q}${star ? ` · Olímpico: ${star}` : ""}`);
      } else {
        const s = g.spec;
        const row = toDbRow({ id: s.id, q: s.q, hint: s.hint, template: s.tpl, params: s.params, rows: g.answers, people: s.people !== false,
          extraMeta: { plan: { day, slot }, starCheck: g.starCheck || null, auto: { family: g.idea.family, kind: g.idea.kind || null, ents: s.ents, known: g.diff.known, total: g.diff.total, rating: s.rating || null, byClaude: !!g.idea.recipe, built: new Date().toISOString(), reviewed: false } } });
        let star = "";
        if (AUTO_APPROVE) { star = pickOlimpico(row); row.status = "approved"; row.day = day; row.slot = slot; row.meta.auto.scheduled = new Date().toISOString(); }
        await write(row);
        lines.push(`${s.q} — ${g.diff.total} answers, ${g.diff.known} well known (e.g. ${g.diff.top5.slice(0, 3).join(", ")})${star ? ` · Olímpico: ${star}` : ""}`);
      }
    }
    if (got.length < open) lines.push(Date.now() - started > BUDGET_MS
      ? `⚠️ Only found ${got.length} of ${open}: the run hit its ${BUDGET_MS / 60e3}-minute limit (the next run carries on).`
      : `⚠️ Only found ${got.length} of ${open} fitting prompts: the idea catalog is running low (add more in automation/catalog.mjs).`);
    report.push([day, `${7 - open + got.length}/7`, lines]);
    saveSkip();
  }
  const left = Object.entries(pool).map(([f, l]) => [f, l.filter(i => !i.dead).length]);
  say("\n## Planned");
  for (const [day, status, lines] of report) { say(`**${day}** · ${status}`); for (const l of lines) say(`- ${l}`); }

  const unused = `Ideas still unused: ${left.map(([f, n]) => `${f} ${n}`).join(", ")} (about ${Math.floor(left.reduce((a, [, n]) => a + n, 0) / 7)} days' worth before checks)`;
  say("\n" + unused);

  await finish([
    `Olímpico autopilot · ${MODE}${DRY ? " · DRY RUN (nothing saved)" : ""} · today ${today} (Eastern)`,
    ...report.map(([day, status, lines]) => `${day} · ${status}` + (lines.some(l => l.startsWith("⚠️")) ? " · short (see the private report)" : "")),
    unused,
    ...(checkedDrafts ? [`Drafts corrected with the football database: ${checkedDrafts}`] : []),
    `AI spend this month $${aiSpent().usd.toFixed(2)}`,
    ...(keyRejected() ? [`⚠️ Claude is off: ${claudeOffReason()}. Until then only prompts whose Olímpico two sources agree on can be scheduled.`] : []),
  ]);
}

main().catch(async e => {
  console.error(e);
  if (PUBLIC) { pub("Failed. Details are in the private report."); await saveReport(sb, MODE + "-failed"); }
  if (SUMMARY) appendFileSync(SUMMARY, PUBLIC ? "\n**Failed.** Details are in the private report.\n" : `\n**Failed:** ${e.message}\n`);
  process.exit(1);
});
