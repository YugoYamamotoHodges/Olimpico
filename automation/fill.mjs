/* Olímpico autopilot: keeps the next week of prompts scheduled. You just check them on the Studio's Schedule page.

   Every run:
     1. Schedules any planned drafts from earlier runs (and tidies them: blocked names out, thin award lists cut).
     2. Looks at the next DAYS_AHEAD days. Any day with fewer than 7 prompts gets new ones, built from Wikidata,
        mixed by family, checked for difficulty, never repeated. Each goes straight onto the schedule with the
        Studio's top suggested Olímpico starred. Edit or remove any of them from the Studio's Schedule page.
   With AUTO_APPROVE=false it saves drafts for review instead, and only the night run (MODE=night)
   schedules tomorrow's leftovers so the game never repeats old prompts.

   Env: SUPABASE_SECRET_KEY (required unless DRY_RUN), MODE=plan|night, DRY_RUN=1, DAYS_AHEAD=7, AUTO_APPROVE=true */
import { readFileSync, writeFileSync, appendFileSync, existsSync, mkdirSync } from "node:fs";
import { createClient } from "@supabase/supabase-js";
import { buildRows, difficulty, toDbRow, pickOlimpico, BLOCKED, crossCheck, titleNames, reconcile, refdbTeam, llmRecall, clubNames } from "./engine.mjs";
import { allIdeas } from "./catalog.mjs";
import { maint } from "./maint.mjs";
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

/* ---------- database ---------- */
async function loadAll() {
  const all = [];
  for (let from = 0; ; from += 1000) {
    const { data, error } = await sb.from("prompts").select("id,status,template,params,day,slot,plan:meta->plan,auto:meta->auto").range(from, from + 999);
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
    if (!taken[day]) { const { data: live } = await sb.from("prompts").select("slot").eq("status", "approved").eq("day", day); taken[day] = new Set((live || []).map(r => r.slot)); }
    /* tidy: drop blocked names; award lists that are too short are missing real winners */
    row.answers = row.answers.filter(a => !BLOCKED.test(a[0]));
    if (row.meta.rows) row.meta.rows = row.meta.rows.filter(x => !BLOCKED.test(x.n));
    if (row.template === "award" && row.answers.length < 15) { row.status = "cut"; row.updated_at = new Date().toISOString(); await write(row); say(`- cut (only ${row.answers.length} winners on Wikidata, real list is longer): ${row.q}`); continue; }
    let slot = row.meta.plan.slot; if (taken[day].has(slot)) { slot = 0; while (taken[day].has(slot)) slot++; }
    if (slot > 6) { say(`- ${day} is full, left as a draft: ${row.q}`); continue; }
    const star = pickOlimpico(row);
    row.status = "approved"; row.day = day; row.slot = slot; taken[day].add(slot);
    row.meta.auto = { ...(row.meta.auto || {}), scheduled: new Date().toISOString(), reviewed: false };
    row.updated_at = new Date().toISOString();
    await write(row);
    say(`- ${day}: ${row.q} · Olímpico: ${star}`);
  }
}

async function main() {
  say(`Olímpico autopilot · ${MODE}${AUTO_APPROVE ? " · schedules directly" : " · drafts for review"}${DRY ? " · DRY RUN (nothing saved)" : ""} · today ${today} (Eastern)`);
  if (MODE === "calibrate") { await import("./calibrate.mjs"); return; }
  if (MODE === "maint") { await maint(sb, { DRY, say }); if (SUMMARY) appendFileSync(SUMMARY, out.join("\n") + "\n"); return; }
  const last0 = addDays(today, DAYS_AHEAD);
  /* 1. planned drafts → schedule (all of them when auto-approving; at night, tomorrow's leftovers otherwise) */
  if (AUTO_APPROVE) await approvePlanned(tomorrow, last0, "Scheduled earlier drafts");
  else if (MODE === "night") await approvePlanned(tomorrow, tomorrow, `Auto-approved for ${tomorrow}`);
  const rows = await loadAll();
  const existing = new Set(rows.map(r => r.id));
  const last = last0;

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
  for (const r of rows.filter(r => r.status === "draft" && r.auto && !r.plan)) reusable.push(r);

  /* idea pool: every catalog idea that isn't already in the database or resting after a failed check */
  const pool = {};
  for (const r of reusable) (pool[describe(r).family] ||= []).push({ ...describe(r), reuse: r.id, key: "reuse:" + r.id });
  const ideas = allIdeas().filter(i => !skip[i.key]);
  let resolveFails = 0;
  for (let i = 0; i < ideas.length; i += 6) await Promise.all(ideas.slice(i, i + 6).map(async idea => {
    try { idea.spec = await idea.make(); idea.ents = idea.spec.ents; } catch (e) { idea.dead = true; resolveFails++; console.log(`  can't resolve ${idea.key}: ${e.message}`); }
  }));
  if (process.env.RESOLVE_ONLY) { for (const i of ideas) if (!i.dead) console.log(`${i.key.padEnd(48)} → ${i.spec.id}  "${i.spec.q}"`); return; }
  for (const idea of ideas) if (!idea.dead && !existing.has(idea.spec.id)) (pool[idea.family] ||= []).push(idea);
  say(`Ideas available: ${Object.entries(pool).map(([f, l]) => `${f} ${l.length}`).join(", ")}${resolveFails ? ` (${resolveFails} couldn't be looked up)` : ""}`);

  /* build = fetch the answers from Wikidata and check the prompt is fair */
  async function build(idea) {
    if (idea.reuse) return { ok: true, reuse: idea.reuse, spec: { ents: idea.ents }, diff: { known: 99 } };
    const s = idea.spec;
    try {
      if (s.precheck) { const why = await s.precheck(); if (why) { skip[idea.key] = { until: addDays(today, 90), why }; return { ok: false, reason: why }; } }
      const t0 = Date.now();
      if (s.prepare) { const why = await s.prepare(s); if (why) { skip[idea.key] = { until: addDays(today, 30), why }; return { ok: false, reason: why }; } }
      const answers = await buildRows(s.cond, s.apps || []);
      if (s.nameFromTitle) titleNames(answers);
      if (s.clubNames) clubNames(answers);
      if (s.keep) { const n = answers.length; answers.splice(0, n, ...answers.filter(s.keep)); }
      if (answers.length >= s.min) { const ai = await llmRecall(s.q, answers); if (ai.used) console.log(`  AI rarity ${s.id}: rated ${ai.rated} answers (${ai.model})`); else if (ai.error) console.log(`  AI rarity ${s.id} skipped: ${ai.error}`); }
      const rk = s.refdbTeams && refdbTeam(s.refdbTeams[0]) ? await reconcile(answers, s.refdbTeams, { add: s.refdbAdd !== false }) : { used: false };
      if (rk.used) console.log(`  reference database ${s.id}: dropped ${rk.dropped} flagged · added ${rk.added} · ${rk.both} confirmed by 2+ sources`);
      else if (s.cross) {
        try { const cr = await crossCheck(answers, ...(x => [x.cats, { extras: x.extras !== false }])(await s.cross()));
          console.log(cr.checked ? `  cross-check ${s.id}: ${cr.both} on both · ${cr.wd} Wikidata only · ${cr.added} added from Wikipedia${cr.missed ? ` · ${cr.missed} Wikipedia names not matched` : ""}` : `  cross-check ${s.id} skipped: ${cr.why}`);
        } catch (e) { console.log(`  cross-check ${s.id} failed: ${e.message}`); }
      }
      const diff = difficulty(answers);
      const secs = ((Date.now() - t0) / 1000).toFixed(0);
      const at = n => answers.filter(r => r.pv >= n).length;
      console.log(`  built ${s.id}: ${answers.length} answers · well known @50k ${at(5e4)} @100k ${at(1e5)} @250k ${at(2.5e5)} · ${secs}s · top: ${diff.top5.join(", ")}`);
      if (answers.length < s.min) { skip[idea.key] = { until: addDays(today, 60), why: `${answers.length} answers` }; return { ok: false, reason: `only ${answers.length} answers (${secs}s)` }; }
      if (diff.known < s.minKnown) { skip[idea.key] = { until: addDays(today, 60), why: `${diff.known} well-known answers` }; return { ok: false, reason: `too obscure: ${diff.known} well-known of ${answers.length} (${secs}s)` }; }
      return { ok: true, spec: s, answers, diff, secs };
    } catch (e) { return { ok: false, reason: "error: " + e.message }; }
  }

  /* ---------- 1. fill the week ---------- */
  const report = [];
  for (let day = tomorrow; day <= last; day = addDays(day, 1)) {
    const open = 7 - (slots[day] ? slots[day].size : 0);
    if (open <= 0) { report.push([day, "full", []]); continue; }
    const got = await fillDay(day, open, placed, pool, build, { onSkip: (i, why) => console.log(`  ${day} skip ${i.key}: ${why}`) });
    /* easiest (most well-known answers) first in the day's running order */
    got.sort((a, b) => b.diff.known - a.diff.known);
    const free = [0, 1, 2, 3, 4, 5, 6].filter(s => !(slots[day] && slots[day].has(s)));
    const lines = [];
    for (const g of got) {
      const slot = free.shift(); take(day, slot);
      if (g.reuse) {
        const row = await fullRow(g.reuse);
        row.meta = { ...(row.meta || {}), plan: { day, slot } };
        let star = "";
        if (AUTO_APPROVE) { star = pickOlimpico(row); row.status = "approved"; row.day = day; row.slot = slot; row.meta.auto = { ...(row.meta.auto || {}), scheduled: new Date().toISOString() }; }
        row.updated_at = new Date().toISOString();
        await write(row); lines.push(`↺ ${row.q}${star ? ` · Olímpico: ${star}` : ""}`);
      } else {
        const s = g.spec;
        const row = toDbRow({ id: s.id, q: s.q, hint: s.hint, template: s.tpl, params: s.params, rows: g.answers, people: s.people !== false,
          extraMeta: { plan: { day, slot }, auto: { family: g.idea.family, kind: g.idea.kind || null, ents: s.ents, known: g.diff.known, total: g.diff.total, built: new Date().toISOString(), reviewed: false } } });
        let star = "";
        if (AUTO_APPROVE) { star = pickOlimpico(row); row.status = "approved"; row.day = day; row.slot = slot; row.meta.auto.scheduled = new Date().toISOString(); }
        await write(row);
        lines.push(`${s.q} — ${g.diff.total} answers, ${g.diff.known} well known (e.g. ${g.diff.top5.slice(0, 3).join(", ")})${star ? ` · Olímpico: ${star}` : ""}`);
      }
    }
    if (got.length < open) lines.push(`⚠️ Only found ${got.length} of ${open} fitting prompts: the idea catalog is running low (add more in automation/catalog.mjs).`);
    report.push([day, `${7 - open + got.length}/7`, lines]);
    saveSkip();
  }
  const left = Object.entries(pool).map(([f, l]) => [f, l.filter(i => !i.dead).length]);
  say("\n## Planned");
  for (const [day, status, lines] of report) { say(`**${day}** · ${status}`); for (const l of lines) say(`- ${l}`); }

  say(`\nIdeas still unused: ${left.map(([f, n]) => `${f} ${n}`).join(", ")} (about ${Math.floor(left.reduce((a, [, n]) => a + n, 0) / 7)} days' worth before checks)`);

  if (SUMMARY) appendFileSync(SUMMARY, out.join("\n") + "\n");
}

main().catch(e => { console.error(e); if (SUMMARY) appendFileSync(SUMMARY, `\n**Failed:** ${e.message}\n`); process.exit(1); });
