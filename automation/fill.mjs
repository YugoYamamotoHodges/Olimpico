/* Olímpico autopilot: keeps the next week of prompts planned so all you do is review.

   Every run:
     1. Looks at the next DAYS_AHEAD days. Any day with fewer than 7 prompts (approved + planned drafts)
        gets new drafts, built from Wikidata, mixed by family, checked for difficulty, never repeated.
        They're saved as drafts with a planned day and slot; players can't see drafts.
   Night run (MODE=night) also:
     2. Approves tomorrow's planned drafts you didn't get to, starring the Studio's top suggested
        Olímpico, so the game never has to repeat old prompts. (Turn off with AUTO_APPROVE=false.)

   Env: SUPABASE_SECRET_KEY (required unless DRY_RUN), MODE=plan|night, DRY_RUN=1, DAYS_AHEAD=7, AUTO_APPROVE=true */
import { readFileSync, writeFileSync, appendFileSync, existsSync, mkdirSync } from "node:fs";
import { createClient } from "@supabase/supabase-js";
import { buildRows, difficulty, toDbRow, rowsFromDb, tierRows, suggestions } from "./engine.mjs";
import { allIdeas } from "./catalog.mjs";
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

async function main() {
  say(`Olímpico autopilot · ${MODE}${DRY ? " · DRY RUN (nothing saved)" : ""} · today ${today} (Eastern)`);
  const rows = await loadAll();
  const existing = new Set(rows.map(r => r.id));
  const last = addDays(today, DAYS_AHEAD);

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
      const answers = await buildRows(s.cond, s.apps || []);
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
        await write(row); lines.push(`↺ ${row.q}`);
      } else {
        const s = g.spec;
        await write(toDbRow({ id: s.id, q: s.q, hint: s.hint, template: s.tpl, params: s.params, rows: g.answers,
          extraMeta: { plan: { day, slot }, auto: { family: g.idea.family, kind: g.idea.kind || null, ents: s.ents, known: g.diff.known, total: g.diff.total, built: new Date().toISOString() } } }));
        lines.push(`${s.q} — ${g.diff.total} answers, ${g.diff.known} well known (e.g. ${g.diff.top5.slice(0, 3).join(", ")})`);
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

  /* ---------- 2. night: approve tomorrow's leftovers so nothing repeats ---------- */
  if (MODE === "night" && AUTO_APPROVE) {
    const { data, error } = await sb.from("prompts").select("id").eq("status", "draft").eq("meta->plan->>day", tomorrow);
    if (error) throw new Error("Supabase: " + error.message);
    const { data: live } = await sb.from("prompts").select("slot").eq("status", "approved").eq("day", tomorrow);
    const taken = new Set((live || []).map(r => r.slot));
    say(`\n## Auto-approved for ${tomorrow}`);
    if (!data.length) say("Nothing left to approve: you reviewed them all.");
    for (const { id } of data) {
      const row = await fullRow(id);
      let slot = row.meta.plan.slot; if (taken.has(slot)) { slot = 0; while (taken.has(slot)) slot++; }
      if (slot > 6) { say(`- skipped (day full): ${row.q}`); continue; }
      const rs = rowsFromDb(row); tierRows(rs, (row.meta && row.meta.gamma) || 1);
      let pick = rs.find(r => r.star);
      if (!pick) {
        pick = suggestions(rs)[0] || rs.filter(r => r.v !== false).sort((a, b) => a.share - b.share)[0];
        const i = row.answers.findIndex(a => a[0] === pick.name);
        row.answers[i] = [row.answers[i][0], 5, ...row.answers[i].slice(2)];
        const m = row.meta.rows && row.meta.rows.find(x => x.n === pick.name); if (m) m.s = true;
      }
      row.status = "approved"; row.day = tomorrow; row.slot = slot; taken.add(slot);
      row.meta.auto = { ...(row.meta.auto || {}), fallback: new Date().toISOString() };
      row.updated_at = new Date().toISOString();
      await write(row);
      say(`- ${row.q} · Olímpico: ${pick.name}`);
    }
  }
  if (SUMMARY) appendFileSync(SUMMARY, out.join("\n") + "\n");
}

main().catch(e => { console.error(e); if (SUMMARY) appendFileSync(SUMMARY, `\n**Failed:** ${e.message}\n`); process.exit(1); });
