/* Fits the rarity weights to what players actually answered, and decides whether Claude's estimate helps.

   For every played prompt that has answer data: share of each answer ∝ views^a × (languages+1)^b × (Claude's %)^w.
   Fits a, b, w separately for people and for things by maximum likelihood on real answers, checks it with
   leave-one-prompt-out, and writes rarity.json only if the AI term really improves predictions on unseen prompts.

   Env: ANTHROPIC_API_KEY (for prompts not yet rated; results cached in state/llm-cache.json), DRY_RUN=1 to only report. */
import fs from "node:fs";
import { createClient } from "@supabase/supabase-js";
import { rowsFromDb, modelFor, LLM_FLOOR } from "./engine.mjs";
import { recall as llmRecall } from "./ai.mjs";

const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", process.env.SUPABASE_SECRET_KEY || "sb_publishable__Yh21HJ3CDo9IZVygg0kaw_QS4UplPH", { auth: { persistSession: false } });
const CACHE = new URL("./state/llm-cache.json", import.meta.url).pathname;
const cache = fs.existsSync(CACHE) ? JSON.parse(fs.readFileSync(CACHE, "utf8")) : {};
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());

const plays = [];
for (let from = 0; ; from += 1000) { const { data, error } = await sb.from("plays").select("prompt_id,canon").not("canon", "is", null).range(from, from + 999); if (error) throw error; plays.push(...data); if (data.length < 1000) break; }
const { data: prompts, error } = await sb.from("prompts").select("id,q,template,params,answers,meta").eq("status", "approved").lt("day", today);
if (error) throw error;
const counts = {};
for (const p of plays) ((counts[p.prompt_id] ||= {})[p.canon] = (counts[p.prompt_id][p.canon] || 0) + 1);

const groups = { people: [], things: [] };
for (const p of prompts) {
  if (!(p.meta && p.meta.rows && p.meta.rows.length) || !counts[p.id]) continue;
  const rows = rowsFromDb(p);
  if (rows.some(r => r.l == null)) {
    if (cache[p.id]) rows.forEach(r => { r.l = cache[p.id][r.name] ?? LLM_FLOOR; });
    else { const ai = await llmRecall(p.q, rows); if (ai.used) { cache[p.id] = Object.fromEntries(rows.map(r => [r.name, r.l])); fs.mkdirSync(new URL("./state/", import.meta.url).pathname, { recursive: true }); fs.writeFileSync(CACHE, JSON.stringify(cache)); } else rows.forEach(r => { r.l = null; }); }
  }
  const y = rows.map(r => counts[p.id][r.name] || 0);
  if (!y.some(Boolean)) continue;
  const X = rows.map(r => [Math.log(Math.max(1, r.pv)), Math.log((r.sl || 0) + 1), Math.log(Math.max(LLM_FLOOR, r.l ?? LLM_FLOOR))]);
  const g = modelFor(p.template, p.params, p.q).b > 1.5 ? "things" : "people";
  groups[g].push({ id: p.id, q: p.q, X, y, hasL: rows.some(r => r.l != null && r.l > LLM_FLOOR) });
}

const nll = (w, data) => { let s = 0; for (const d of data) { const z = d.X.map(x => w[0] * x[0] + w[1] * x[1] + w[2] * x[2]); const m = Math.max(...z); const lse = m + Math.log(z.reduce((a, v) => a + Math.exp(v - m), 0)); d.y.forEach((c, i) => { if (c) s -= c * (z[i] - lse); }); } return s; };
/* Nelder–Mead over the free parameters */
function fit(data, free, start = [0.3, 1, 0]) {
  const f = v => { const w = start.slice(); free.forEach((k, i) => { w[k] = v[i]; }); return nll(w, data); };
  let s = [free.map(k => start[k])]; for (let i = 0; i < free.length; i++) { const v = s[0].slice(); v[i] += 0.5; s.push(v); }
  for (let it = 0; it < 400; it++) {
    s.sort((a, b) => f(a) - f(b));
    const c = s[0].map((_, j) => s.slice(0, -1).reduce((a, v) => a + v[j], 0) / (s.length - 1)), w = s[s.length - 1];
    const r = c.map((x, j) => x + (x - w[j])); 
    if (f(r) < f(s[0])) { const e = c.map((x, j) => x + 2 * (x - w[j])); s[s.length - 1] = f(e) < f(r) ? e : r; }
    else if (f(r) < f(s[s.length - 2])) s[s.length - 1] = r;
    else { const k = c.map((x, j) => x + 0.5 * (w[j] - x)); if (f(k) < f(w)) s[s.length - 1] = k; else s = s.map(v => v.map((x, j) => s[0][j] + 0.5 * (x - s[0][j]))); }
  }
  s.sort((a, b) => f(a) - f(b));
  const w = start.slice(); free.forEach((k, i) => { w[k] = s[0][i]; }); return w;
}
const cv = (data, free) => data.reduce((t, d, i) => t + nll(fit(data.filter((_, j) => j !== i), free), [d]), 0);

const out = {}, lines = [];
for (const [g, data] of Object.entries(groups)) {
  const withL = data.filter(d => d.hasL);
  lines.push(`\n## ${g}: ${data.length} played prompts (${withL.length} with AI estimates), ${data.reduce((a, d) => a + d.y.reduce((x, y) => x + y, 0), 0)} answers`);
  if (data.length < 4) { lines.push("Not enough data yet; keeping the current weights."); continue; }
  const base = fit(data, [0, 1]), cvBase = cv(data, [0, 1]);
  lines.push(`views+languages: a=${base[0].toFixed(2)} b=${base[1].toFixed(2)} · held-out error ${cvBase.toFixed(1)}`);
  out[g] = { a: +base[0].toFixed(3), b: +base[1].toFixed(3), w: 0, a0: +base[0].toFixed(3), b0: +base[1].toFixed(3) };   /* a0/b0: for answer lists without AI estimates */
  if (withL.length >= 4) {
    const full = fit(withL, [0, 1, 2]), cvFull = cv(withL, [0, 1, 2]), cvB2 = cv(withL, [0, 1]);
    lines.push(`+ AI estimate:    a=${full[0].toFixed(2)} b=${full[1].toFixed(2)} w=${full[2].toFixed(2)} · held-out error ${cvFull.toFixed(1)} vs ${cvB2.toFixed(1)} without (same prompts)`);
    if (cvFull < cvB2 - 1) { out[g] = { ...out[g], a: +full[0].toFixed(3), b: +full[1].toFixed(3), w: +full[2].toFixed(3) }; lines.push(`→ the AI estimate helps on unseen prompts: using it (${((1 - cvFull / cvB2) * 100).toFixed(1)}% better).`); }
    else lines.push("→ the AI estimate doesn't help on unseen prompts yet: not using it.");
  }
}
out.fitted = today;
lines.push("\n```json\n" + JSON.stringify(out, null, 1) + "\n```");
console.log(lines.join("\n"));
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, lines.join("\n") + "\n");
/* only write when the AI estimate was actually tested (needs ANTHROPIC_API_KEY); otherwise just report */
const tested = Object.values(groups).some(d => d.filter(x => x.hasL).length >= 4);
if (!tested) console.log("\nNo AI estimates (is ANTHROPIC_API_KEY set?): rarity.json left unchanged.");
if (tested && !/^(1|true)$/i.test(process.env.DRY_RUN || "")) fs.writeFileSync(new URL("./rarity.json", import.meta.url), JSON.stringify(out, null, 1) + "\n");
