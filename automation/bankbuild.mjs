/* Builds the prompt bank (bank.mjs) into drafts in Supabase, for Yugo to review in the Studio.

   For each recipe not built yet:
     1. Claude drafts the answers, reading the recipe's reference Wikipedia pages if it has any (so recent winners count).
     2. Every answer that should be on Wikipedia must be, as the right kind of thing (a club, a player…), else it's dropped.
     3. Second source: the answer is linked from a reference page, passes the recipe's fixed rule, or its own article
        states the fact. Claude checks the rest again in a separate call: with a second source for the recipe, only
        "certain" survives; without one, only what it calls wrong is dropped, and "not sure" stays, shown in orange
        in the Studio for review and never the Olímpico.
     4. Rarity from Wikipedia fame (or Claude's share estimates for plain-word answers), then the usual Olímpico check.
     5. Saved as a draft (meta.auto.family "bank"). Yugo said yes to these prompts in chat, so one with a certain Olímpico goes
        straight into the bank; one without waits in the Studio for him to pick it. The autopilot schedules 4–5 bank
        prompts a day, and an event prompt (on: a date) on its own day.

   The repo is public: run with PUBLIC_LOG=1 and everything but counts goes to the private report.
   Env: SUPABASE_SECRET_KEY, ANTHROPIC_API_KEY, ONLY=<id,id> to build just those, REBUILD=1 to rebuild existing drafts,
        DRY_RUN=1 to save nothing, BANK_LEAVE=<$> Claude budget to leave for the autopilot this month (default 1). */
import { PUBLIC, pub, saveReport } from "./publiclog.mjs";
import { createClient } from "@supabase/supabase-js";
import { BANK } from "./bank.mjs";
import { buildRows, fetchViews, titleNames, titlesToIds, norm, cleanLabel, toDbRow, tierRows, RARITY, sparql } from "./engine.mjs";
import { wp, wikitext, links, canonicalTitles, wikipediaSays, titleOf } from "./wiki.mjs";
import { ask, AUDIENCE, MODELS, verifyAnswers, recall, available as aiAvailable, spent, keyRejected, claudeOffReason } from "./ai.mjs";
import { confirmStar } from "./star.mjs";

const KEY = process.env.SUPABASE_SECRET_KEY, DRY = !!process.env.DRY_RUN;
const sb = createClient("https://qoizyuoqcjldpcxpkzdg.supabase.co", KEY || "none", { auth: { persistSession: false } });
const BUDGET = +(process.env.LLM_BUDGET || 4.5), LEAVE = +(process.env.BANK_LEAVE ?? 1);
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());

/* what each answer type must be on Wikidata */
const TYPE = {
  player: "?item wdt:P106 wd:Q937857 .",
  club: "?item wdt:P31/wdt:P279* wd:Q476028 .",
  nation: "?item wdt:P31/wdt:P279* wd:Q6979593 .",
  stadium: "?item wdt:P31/wdt:P279* wd:Q483110 .",
  city: "?item wdt:P31/wdt:P279* wd:Q486972 .",
  person: "?item wdt:P31 wd:Q5 .",
  school: "?item wdt:P31/wdt:P279* wd:Q2385804 .",
  game: "?item wdt:P31/wdt:P279* wd:Q7889 .",
  work: "{ ?item wdt:P31/wdt:P279* wd:Q11424 } UNION { ?item wdt:P31/wdt:P279* wd:Q5398426 } UNION { ?item wdt:P31/wdt:P279* wd:Q15416 }",
  any: "",
};
const PEOPLE = new Set(["player", "person"]);
const PLAIN_MODEL = { a: 0, b: 0, w: 1 };   /* plain-word answers: rarity from Claude's share estimates alone */

const log = (...a) => console.log(...a);

async function refPages(titles = []) {
  const out = [];
  for (const t of titles) {
    try { const text = await wikitext(t); if (text) out.push({ title: t, text }); else log(`  reference page missing: ${t}`); }
    catch (e) { log(`  reference page failed: ${t}: ${e.message}`); }
  }
  return out;
}

/* step 1: Claude's draft list. Returns [{ title, aka: [] }] */
async function draft(b, pages) {
  const plain = b.type === "plain";
  const ctx = pages.map(p => `--- Wikipedia: ${p.title} (wikitext, may be cut) ---\n${p.text.slice(0, 45000 / Math.max(1, pages.length))}`).join("\n\n");
  const j = await ask(MODELS.review, `${AUDIENCE}

Prompt: "${b.q}"${b.hint ? `\nHint shown to players: "${b.hint}"` : ""}
What counts: ${b.ask}
${ctx ? `\nUse these reference pages (they are newer than your training data: trust them for recent seasons and winners):\n\n${ctx}\n` : ""}
List every correct answer you are sure of, the best known first, at most ${b.max}. ${plain ? "Give each as the short name players would type." : "Give each as its exact English Wikipedia article title."}
For each, add up to 3 other names players might type (short names, nicknames, other spellings); none is fine.
Only include answers you are certain are correct. No explanations.
Reply with ONLY this JSON object: {"answers": [["${plain ? "Throw-in" : "Kaká"}", ["${plain ? "throw" : "Kaka"}"]], ["…", []]]}`, Math.min(16000, 400 + b.max * 28), "bank draft");
  if (!j || !Array.isArray(j.answers)) return null;
  const seen = new Set(), out = [];
  for (const a of j.answers) {
    const title = String(Array.isArray(a) ? a[0] : a.title || a).trim(); if (!title) continue;
    const k = norm(title); if (seen.has(k)) continue; seen.add(k);
    out.push({ title, aka: (Array.isArray(a) && Array.isArray(a[1]) ? a[1] : []).map(String).filter(x => x.trim()).slice(0, 3) });
  }
  return out.slice(0, b.max);
}

/* step 2: Wikipedia articles, as answer rows. r.typeOk says whether Wikidata has it as the right kind of thing; ones that
   aren't are kept only if a reference page names them (Wikidata's occupation data has gaps: two Golden Boy winners lacked it). */
const tkey = t => norm(String(t).normalize("NFC"));
/* a name with no article of its own ("Anderson") → the article Wikipedia's search finds for it as this kind of thing
   ("Anderson (footballer, born 1988)"), if that article's title starts with the name */
const SEARCH_WORD = { player: "footballer", club: "football club", nation: "national football team", stadium: "stadium", city: "city", person: "football", school: "university", game: "video game", work: "football film", any: "" };
async function searchTitle(name, type) {
  try {
    const j = await wp(`action=query&list=search&srlimit=3&srsearch=${encodeURIComponent(`${name} ${SEARCH_WORD[type] || ""}`.trim())}`);
    const hit = ((j.query && j.query.search) || []).find(h => norm(h.title).startsWith(norm(name)));
    return hit ? hit.title : null;
  } catch { return null; }
}
async function resolve(b, items) {
  const canon = await canonicalTitles(items.map(i => i.title));
  for (const i of items) if (!canon.has(i.title)) { const t = await searchTitle(i.title, b.type); if (t) canon.set(i.title, t); }
  const byTitle = new Map();
  for (const i of items) { const t = canon.get(i.title); if (t && !byTitle.has(tkey(t))) byTitle.set(tkey(t), i); }
  const missing = items.filter(i => !canon.has(i.title)).map(i => i.title);
  if (!byTitle.size) return { rows: [], missing };
  const ids = await titlesToIds([...new Set(items.map(i => canon.get(i.title)).filter(Boolean))]);
  const rows = [], typeOk = new Set();
  for (let i = 0; i < ids.length; i += 200) {
    const vals = ids.slice(i, i + 200).map(q => "wd:" + q).join(" ");
    rows.push(...await buildRows(`__CORE__VALUES ?item { ${vals} }__POST__`, [], { views: false }));
    if (TYPE[b.type]) for (const x of await sparql(`SELECT DISTINCT ?item WHERE { VALUES ?item { ${vals} } ${TYPE[b.type]} }`)) typeOk.add(x.item.value.split("/").pop());
  }
  titleNames(rows);
  /* "Pontiac, Michigan" is typed "Pontiac" */
  if (b.type === "city") for (const r of rows) if (/,/.test(r.name)) { r.al.unshift(r.name); r.name = r.name.replace(/,.*$/, "").trim(); }
  for (const r of rows) {
    r.typeOk = !TYPE[b.type] || typeOk.has(r.qid);
    const src = byTitle.get(tkey(titleOf(r.article))); if (!src) continue;
    const have = new Set([norm(r.name), ...r.al.map(norm)]);
    for (const a of src.aka) { const k = norm(cleanLabel(a)); if (k.length >= 3 && !have.has(k)) { r.al.push(cleanLabel(a)); have.add(k); } }
    r.al = r.al.slice(0, 10);
  }
  const got = new Set(rows.map(r => tkey(titleOf(r.article))));
  const noItem = [...byTitle.keys()].filter(t => !got.has(t)).map(t => byTitle.get(t).title);
  return { rows, missing: [...missing, ...noItem] };
}

/* step 3: second sources. Marks r.c = "both" where one confirms. Returns whether the recipe has a second source at all. */
async function secondSource(b, rows, pages) {
  let has = false;
  if (pages.length) {
    has = true;
    if (b.type === "plain") {
      const text = pages.map(p => p.text).join("\n").toLowerCase();
      for (const r of rows) if ([r.name, ...r.al].some(n => n.length >= 3 && text.includes(n.toLowerCase()))) r.c = "both";
    } else {
      const linked = await canonicalTitles([...new Set(pages.flatMap(p => links(p.text)))]);
      const set = new Set([...linked.values()].map(tkey));
      /* the page's text too, with template pipes read as spaces: {{sortname|Rafael|van der Vaart}} names Rafael van der Vaart */
      const text = " " + norm(pages.map(p => p.text.replace(/[|{}\[\]=]/g, " ")).join(" ")) + " ";
      const said = n => { const k = norm(n); return k.length >= 4 && text.includes(" " + k + " "); };
      for (const r of rows) if (set.has(tkey(titleOf(r.article))) || said(cleanLabel(titleOf(r.article))) || said(r.name)) r.c = "both";
    }
  }
  if (b.rule) { has = true; for (const r of rows) if (b.rule(titleOf(r.article) || r.name) || b.rule(r.name)) r.c = "both"; }
  if (b.says) {
    has = true;
    const ok = await wikipediaSays(rows.filter(r => r.c !== "both").map(r => titleOf(r.article)), b.says);
    for (const r of rows) if (ok.has(titleOf(r.article))) r.c = "both";
  }
  return has;
}

/* step 3b: Claude's separate second look at everything no second source confirmed.
   With a second source for the recipe, only "certain" survives (the source already had its chance to confirm).
   Without one (badges, kits, nicknames…), only what Claude says is wrong is dropped: "not sure" stays as an accepted answer,
   marked c = "unsure" so the Studio shows it in orange for Yugo to check, and it is never the Olímpico. A wrong extra answer
   costs a player nothing; a missing right one marks a correct guess wrong. */
async function strictCheck(b, rows, has) {
  const todo = rows.filter(r => r.c !== "both");
  const keep = new Set(rows.filter(r => r.c === "both"));
  for (let i = 0; i < todo.length; i += 40) {
    const chunk = todo.slice(i, i + 40);
    const v = await verifyAnswers(b.q, b.hint, chunk.map(r => r.name));
    if (!v) return null;   /* no Claude: can't check, so the recipe waits */
    for (const r of chunk) {
      const verdict = v.get(r.name);
      if (verdict === "yes") keep.add(r);
      else if (!has && verdict === "unsure") { r.c = "unsure"; keep.add(r); }
    }
  }
  return rows.filter(r => keep.has(r));
}

async function buildOne(b) {
  log(`\n## ${b.id}: ${b.q}`);
  const pages = await refPages(b.ref);
  const items = await draft(b, pages);
  if (!items) return { ok: false, why: "Claude's draft list didn't come back" };
  log(`  Claude listed ${items.length}`);

  let rows, dropped = [];
  if (b.type === "plain") rows = items.map(i => ({ name: i.title, qid: null, pv: 1, sl: 0, article: "", al: i.aka, v: true, typeOk: true }));
  else {
    const r = await resolve(b, items);
    rows = r.rows;
    dropped = r.missing.map(t => `${t} (no Wikipedia article)`);
    if (dropped.length) log(`  dropped ${dropped.length}: ${dropped.slice(0, 30).join("; ")}`);
  }

  const has = await secondSource(b, rows, pages);
  const wrongType = rows.filter(r => !r.typeOk && r.c !== "both");
  if (wrongType.length) { log(`  dropped ${wrongType.length} that Wikidata doesn't have as a ${b.type}: ${wrongType.map(r => r.name).join("; ")}`); rows = rows.filter(r => !wrongType.includes(r)); dropped.push(...wrongType.map(r => `${r.name} (not a ${b.type})`)); }
  const both = rows.filter(r => r.c === "both").length;
  const checked = await strictCheck(b, rows, has);
  if (!checked) return { ok: false, why: "Claude unavailable for the strict check" };
  const removed = rows.filter(r => !checked.includes(r)).map(r => r.name);
  if (removed.length) log(`  strict check removed ${removed.length}: ${removed.join("; ")}`);
  rows = checked;
  /* "wd" = one source plus Claude's strict check: fine as an answer, never the Olímpico. Without any second source for the
     recipe, every answer is in the same position, so none is marked (the Olímpico check still has to be certain). */
  for (const r of rows) if (r.c !== "both" && r.c !== "unsure") r.c = has ? "wd" : null;
  const unsure = rows.filter(r => r.c === "unsure").length;
  log(`  ${rows.length} answers · ${both} confirmed by a second source · ${rows.length - both - unsure} by Claude's strict check · ${unsure} kept as not sure (orange in the Studio)`);
  if (rows.length < (b.min ?? 8)) return { ok: false, why: `only ${rows.length} answers (needs ${b.min ?? 8})` };

  /* rarity */
  let model = PEOPLE.has(b.type) ? RARITY.people : RARITY.things;
  if (b.type === "plain") {
    const rc = await recall(b.q, rows);
    if (!rc.used) for (const r of rows) r.l = 1;
    model = PLAIN_MODEL;
  } else {
    await fetchViews(rows);
    for (const r of rows) if (r.pv == null) r.pv = 30 * r.sl * r.sl;
  }
  rows.sort((x, y) => (y.pv * (y.sl + 1)) - (x.pv * (x.sl + 1)));

  const row = toDbRow({ id: b.id, q: b.q, hint: b.hint || "", template: "bank", params: { bank: b.id }, rows, people: PEOPLE.has(b.type),
    extraMeta: { auto: { family: "bank", theme: b.theme, ents: [], kind: null, bank: { approved: false, on: b.on || null, built: today, type: b.type, confirmed: both, unsure: rows.filter(r => r.c === "unsure").length, strict: rows.filter(r => r.c !== "both" && r.c !== "unsure").length, dropped: dropped.length + removed.length }, known: rows.filter(r => r.pv >= 250000).length } } });
  if (b.type === "plain") { tierRows(rows, model); row.answers = rows.map(r => [r.name, r.tier, ...r.al]); row.meta.model = model; }

  let star;
  try { star = await confirmStar(row); } catch (e) { return { ok: false, why: e.message }; }
  if (!star) log("  no Olímpico answer could be confirmed: saved without one (pick it in the Studio)");
  /* Yugo said yes to the bank's prompts in chat, so a prompt with a certain Olímpico goes straight into the bank.
     One without (or a recipe marked review: true) waits in the Studio for him. */
  row.meta.auto.bank.approved = !!star && !b.review;
  log(`  Olímpico: ${star || "none"} · tiers ${[1, 2, 3, 4, 5].map(t => row.answers.filter(a => a[1] === t).length).join("/")}`);
  if (!DRY) { const { error } = await sb.from("prompts").upsert(row); if (error) return { ok: false, why: "save failed: " + error.message }; }
  return { ok: true, n: rows.length, star: !!star };
}

async function main() {
  if (!KEY && !DRY) { pub("SUPABASE_SECRET_KEY isn't set."); process.exit(1); }
  if (!aiAvailable()) { pub("ANTHROPIC_API_KEY isn't set: the bank needs Claude."); process.exit(1); }
  const only = process.env.ONLY ? new Set(process.env.ONLY.split(",").map(s => s.trim())) : null;
  const { data: have, error } = await sb.from("prompts").select("id,status").like("id", "bank-%");
  if (error && !DRY) throw error;
  const exists = new Map((have || []).map(r => [r.id, r.status]));
  /* drafts built before automatic approval: into the bank now if they have their Olímpico (and keep each one's event date in step) */
  const rebuilding = new Set(BANK.filter(b => process.env.REBUILD && (!only || only.has(b.id))).map(b => b.id));
  let approvedNow = 0;
  for (const b of BANK) {
    if (exists.get(b.id) !== "draft" || rebuilding.has(b.id)) continue;
    const { data: row } = await sb.from("prompts").select("id,answers,meta").eq("id", b.id).single();
    const auto = (row && row.meta && row.meta.auto) || {}, bank = auto.bank || {};
    const want = { approved: bank.approved || (!b.review && row.answers.some(a => a[1] === 5)), on: b.on || null };
    if (want.approved === !!bank.approved && want.on === (bank.on || null)) continue;
    if (want.approved && !bank.approved) approvedNow++;
    if (!DRY) await sb.from("prompts").update({ meta: { ...row.meta, auto: { ...auto, bank: { ...bank, ...want } } } }).eq("id", b.id);
  }
  if (approvedNow) pub(`Added ${approvedNow} built drafts to the bank`);
  /* a bank prompt already scheduled ahead whose recipe now has an event date: back to the drafts, so it waits for its day
     (the autopilot refills the day it leaves) */
  let held = 0;
  for (const b of BANK) {
    if (!b.on || exists.get(b.id) !== "approved") continue;
    const { data: row } = await sb.from("prompts").select("*").eq("id", b.id).single();
    if (!row || !row.day || row.day <= today || row.day === b.on) continue;
    const auto = (row.meta && row.meta.auto) || {}, bank = auto.bank || {};
    if (!DRY) await sb.from("prompts").update({ status: "draft", day: null, slot: null, updated_at: new Date().toISOString(),
      meta: { ...row.meta, auto: { ...auto, bank: { ...bank, on: b.on } } } }).eq("id", b.id);
    exists.set(b.id, "draft"); held++;
  }
  if (held) pub(`Held ${held} scheduled prompt${held > 1 ? "s" : ""} back for ${held > 1 ? "their" : "its"} event day`);
  const todo = BANK.filter(b => (!only || only.has(b.id)) && (process.env.REBUILD ? exists.get(b.id) !== "approved" : !exists.has(b.id)));
  pub(`Prompt bank · ${BANK.length} recipes · ${exists.size} already built · building ${todo.length}${DRY ? " · DRY RUN" : ""}`);
  const results = [];
  for (const b of todo) {
    if (spent().usd > BUDGET - LEAVE) { pub(`Stopped: Claude spend this month $${spent().usd.toFixed(2)}, leaving $${LEAVE} for the autopilot. The next run carries on.`); break; }
    if (keyRejected()) { pub(`Stopped: ${claudeOffReason()}. The next run carries on.`); break; }
    let res;
    try { res = await buildOne(b); } catch (e) { res = { ok: false, why: "error: " + e.message }; }
    if (keyRejected() && !res.ok) { pub(`Stopped: ${claudeOffReason()}. The next run carries on.`); break; }
    results.push([b, res]);
    pub(`${b.id} · ${res.ok ? `built, ${res.n} answers${res.star ? "" : ", no Olímpico yet"}` : "not built: " + res.why}`);
  }
  pub(`Built ${results.filter(([, r]) => r.ok).length} of ${results.length} · Claude spend this month $${spent().usd.toFixed(2)} · drafts are in the Studio`);
  if (PUBLIC) { const p = DRY ? null : await saveReport(sb, "bank"); pub(p ? `Full report (private): Supabase → Storage → reports → ${p}` : "Full report not saved."); }
}

main().catch(async e => { console.error(e); pub("Failed. Details are in the private report."); if (PUBLIC && !DRY) await saveReport(sb, "bank-failed"); process.exit(1); });
