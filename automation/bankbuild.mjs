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
import { buildRows, fetchViews, titleNames, titlesToIds, norm, cleanLabel, toDbRow, tierRows, RARITY, sparql, CAP, setStar } from "./engine.mjs";
import { wp, wikitext, links, canonicalTitles, wikipediaSays, titleOf } from "./wiki.mjs";
import { ask, AUDIENCE, MODELS, verifyAnswers, recall, available as aiAvailable, spent, keyRejected, claudeOffReason } from "./ai.mjs";
import { confirmStar } from "./star.mjs";
import { factList, redirectNames, usefulRedirect } from "./facts.mjs";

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
Reply with ONLY this JSON object: {"answers": [["${plain ? "Throw-in" : "Kaká"}", ["${plain ? "throw" : "Kaka"}"]], ["…", []]]}`, Math.min(20000, 6000 + b.max * 28), "bank draft", { think: true });
  if (!j || !Array.isArray(j.answers)) return null;
  const seen = new Set(), out = [];
  for (const a of j.answers) {
    const title = String(Array.isArray(a) ? a[0] : a.title || a).trim(); if (!title) continue;
    const k = norm(title); if (seen.has(k)) continue; seen.add(k);
    out.push({ title, aka: (Array.isArray(a) && Array.isArray(a[1]) ? a[1] : []).map(String).filter(x => x.trim()).slice(0, 3) });
  }
  return out.slice(0, b.max);
}
/* step 3c: what's still missing? A right answer that isn't on the list marks a correct guess wrong (Kanté, Highbury, Ben White),
   so Claude looks at the finished list once more. Its additions go through the same checks. Returns [{ title, aka }] */
async function missingFrom(b, rows, context) {
  const j = await ask(MODELS.review, `${AUDIENCE}

Prompt: "${b.q}"${b.hint ? `\nHint shown to players: "${b.hint}"` : ""}
What counts: ${b.ask}
${context ? `\nReference pages:\n\n${context}\n` : ""}
Accepted answers so far:
${rows.map(r => r.name).join("; ")}

Which correct answers are missing? Think first about what players would actually type, the most famous ones above all, then go
through it systematically (season by season, club by club, or country by country, whichever fits). List up to 40, best known first,
only ones you're certain of, each as its exact ${b.type === "plain" ? "short name" : "English Wikipedia article title"} with up to 3 other names players might type.
Reply with ONLY this JSON object (an empty list if nothing is missing): {"answers": [["Ben White (footballer)", ["White"]]]}`, 8000, "bank missing", { think: true });
  const have = new Set(rows.flatMap(r => [r.name, titleOf(r.article), ...r.al]).filter(Boolean).map(norm));
  return ((j && j.answers) || []).map(a => ({ title: String(Array.isArray(a) ? a[0] : a).trim(), aka: Array.isArray(a) && Array.isArray(a[1]) ? a[1].map(String).slice(0, 3) : [] })).filter(i => i.title && !have.has(norm(i.title)));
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
async function resolve(b, items, retry = false) {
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
  /* a famous namesake (Chris Brown the singer, Saint Lucia the island): look for the one that is this kind of thing */
  if (!retry) {
    const wrong = rows.filter(r => !r.typeOk), again = [];
    for (const r of wrong) {
      const src = byTitle.get(tkey(titleOf(r.article))), name = cleanLabel(titleOf(r.article));
      const t = await searchTitle(name, b.type);
      if (t && !byTitle.has(tkey(t))) { byTitle.set(tkey(t), null); again.push({ title: t, aka: (src && src.aka) || [] }); }
    }
    if (again.length) { const r2 = await resolve(b, again, true); rows.push(...r2.rows.filter(r => r.typeOk && !rows.some(x => x.qid === r.qid))); }
  }
  const got = new Set(rows.map(r => tkey(titleOf(r.article))));
  const noItem = [...byTitle.keys()].filter(t => !got.has(t) && byTitle.get(t)).map(t => byTitle.get(t).title);
  return { rows, missing: [...missing, ...noItem] };
}

/* step 3: second sources. Returns whether the recipe has one at all.
   A fixed rule or the answer's own article confirms it (r.c = "both"). A reference page that only names it doesn't: the Champions
   League records page names Buffon, who never won it. So that sets r.named, and Claude then checks the answer against the page. */
async function secondSource(b, rows, pages) {
  let has = false;
  if (pages.length) {
    has = true;
    if (b.type === "plain") {
      const text = pages.map(p => p.text).join("\n").toLowerCase();
      for (const r of rows) if ([r.name, ...r.al].some(n => n.length >= 3 && text.includes(n.toLowerCase()))) r.named = true;
    } else {
      const linked = await canonicalTitles([...new Set(pages.flatMap(p => links(p.text)))]);
      const set = new Set([...linked.values()].map(tkey));
      /* the page's text too, with template pipes read as spaces: {{sortname|Rafael|van der Vaart}} names Rafael van der Vaart */
      const text = " " + norm(pages.map(p => p.text.replace(/[|{}\[\]=]/g, " ")).join(" ")) + " ";
      const said = n => { const k = norm(n); return k.length >= 4 && text.includes(" " + k + " "); };
      for (const r of rows) if (set.has(tkey(titleOf(r.article))) || said(cleanLabel(titleOf(r.article))) || said(r.name)) r.named = true;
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

const context = pages => pages.map(p => `--- Wikipedia: ${p.title} (wikitext, may be cut) ---\n${p.text.slice(0, 45000 / Math.max(1, pages.length))}`).join("\n\n");

/* step 3b: Claude checks every answer no fixed source confirmed, facts first, with the reference pages in front of it.
   "no" is always dropped. "yes" on an answer the reference page names = confirmed ("both"). "Not sure" is kept as an accepted
   answer if a reference page names it, or if the recipe has no second source (badges, kits, nicknames…): marked c = "unsure" so the
   Studio shows it in orange, and never the Olímpico. A wrong extra answer costs a player nothing; a missing right one does.
   Recipes marked strict: true (claims with a clear record) keep only "yes". */
async function strictCheck(b, rows, has, pages) {
  const todo = rows.filter(r => r.c !== "both"), keep = new Set(rows.filter(r => r.c === "both"));
  for (let i = 0; i < todo.length; i += 40) {
    const chunk = todo.slice(i, i + 40);
    /* the article title tells two players of the same name apart */
    const label = r => { const t = titleOf(r.article); return t && /\(/.test(t) ? t : r.name; };
    const v = await verifyAnswers(b.q, [b.hint, b.ask].filter(Boolean).join(" "), chunk.map(label), { context: context(pages) });
    if (!v) return null;   /* no Claude: can't check, so the recipe waits */
    for (const r of chunk) {
      const verdict = v.get(label(r));
      if (verdict === "yes") { r.c = r.named ? "both" : has ? "wd" : null; keep.add(r); }
      else if (verdict === "unsure" && !b.strict && (!has || r.named)) { r.c = "unsure"; keep.add(r); }
    }
  }
  return rows.filter(r => keep.has(r));
}

/* accept the short names an article is also known by, unless the name already belongs to another answer */
export function addRedirects(rows, names) {
  const taken = new Map(); for (const r of rows) for (const n of [r.name, ...r.al]) taken.set(norm(n), r);
  for (const r of rows) for (const t of (names.get(titleOf(r.article)) || []).filter(usefulRedirect)) {
    if (r.al.length >= 16) break;
    const k = norm(t); if (k.length < 3 || taken.has(k)) continue;
    r.al.push(t); taken.set(k, r);
  }
}

export async function buildOne(b, { onRow = null, keep = null } = {}) {
  log(`\n## ${b.id}: ${b.q}`);
  const pages = await refPages(b.ref);
  let rows = [], dropped = [], removed = [], has = !!b.facts;
  /* turn a list of names into checked answers and add them to rows. Returns false when Claude can't check. */
  async function add(items, exact = false) {
    let fresh;
    if (b.type === "plain") fresh = items.map(i => ({ name: i.title, qid: null, pv: 1, sl: 0, article: "", al: i.aka, v: true, typeOk: true }));
    else {
      const r = await resolve(b, items, exact);   /* exact titles need no search for a namesake */
      fresh = r.rows; dropped.push(...r.missing.map(t => `${t} (no Wikipedia article)`));
    }
    const had = new Set(rows.map(r => r.qid || norm(r.name)));
    fresh = fresh.filter(r => !had.has(r.qid || norm(r.name)));
    if (exact) for (const r of fresh) r.c = "both";
    has = await secondSource(b, fresh.filter(r => r.c !== "both"), pages) || has;
    /* Wikidata's occupation data has gaps, so an answer a reference page or category lists stays; a rule about the name can't vouch for
       what the thing is (Saint Lucia passed the "Saint" rule for clubs) */
    const wrongType = fresh.filter(r => !r.typeOk && !r.named && !(exact && r.c === "both"));
    if (wrongType.length) { log(`  dropped ${wrongType.length} that Wikidata doesn't have as a ${b.type}: ${wrongType.map(r => r.name).join("; ")}`); fresh = fresh.filter(r => !wrongType.includes(r)); dropped.push(...wrongType.map(r => `${r.name} (not a ${b.type})`)); }
    const checked = await strictCheck(b, fresh, has, pages);
    if (!checked) return false;
    const out = fresh.filter(r => !checked.includes(r)).map(r => r.name);
    if (out.length) log(`  check removed ${out.length}: ${out.join("; ")}`);
    removed.push(...out); rows.push(...checked);
    return true;
  }
  if (b.facts) {
    const list = await factList(b.facts);
    log(`  Wikipedia's records list ${list.length}`);
    if (!await add(list, true)) return { ok: false, why: "Claude unavailable for the check" };
  }
  if (!b.facts || b.facts.plus) {
    const items = await draft(b, pages);
    /* a recipe with its own records can do without Claude's extras; one without can't */
    if (!items && !b.facts) return { ok: false, why: "Claude's draft list didn't come back" };
    log(`  Claude listed ${items ? items.length : "nothing (unavailable)"}`);
    if (items && !await add(items) && !b.facts) return { ok: false, why: "Claude unavailable for the check" };
    const more = !items ? [] : await missingFrom(b, rows, context(pages));
    if (more.length) { log(`  Claude found ${more.length} more: ${more.map(i => i.title).join("; ")}`); if (!await add(more) && !b.facts) return { ok: false, why: "Claude unavailable for the check" }; }
  }
  if (dropped.length) log(`  dropped ${dropped.length}: ${dropped.slice(0, 30).join("; ")}`);
  if (["club", "stadium", "game", "work", "school"].includes(b.type)) {
    const names = await redirectNames(rows.map(r => titleOf(r.article)).filter(Boolean));
    addRedirects(rows, names);
  }
  const both = rows.filter(r => r.c === "both").length;
  const unsure = rows.filter(r => r.c === "unsure").length;
  log(`  ${rows.length} answers · ${both} confirmed · ${rows.length - both - unsure} by Claude's check · ${unsure} kept as not sure (orange in the Studio)`);
  if (rows.length < (b.min ?? 8)) return { ok: false, why: `only ${rows.length} answers (needs ${b.min ?? 8})` };

  /* rarity */
  let model = PEOPLE.has(b.type) ? RARITY.people : RARITY.things;
  if (b.type === "plain") {
    const rc = await recall(b.q, rows);
    if (!rc.used) for (const r of rows) r.l = 1;
    model = PLAIN_MODEL;
  } else {
    /* a list from records can run to thousands (college players): only the most widely covered get a page-view lookup */
    if (rows.length > CAP * 2) rows = rows.sort((x, y) => y.sl - x.sl).slice(0, CAP * 2);
    await fetchViews(rows);
    for (const r of rows) if (r.pv == null) r.pv = 30 * r.sl * r.sl;
  }
  rows.sort((x, y) => (y.pv * (y.sl + 1)) - (x.pv * (x.sl + 1)));
  if (rows.length > CAP) { log(`  kept the best known ${CAP} of ${rows.length}`); rows = rows.slice(0, CAP); }

  const row = toDbRow({ id: b.id, q: b.q, hint: b.hint || "", template: "bank", params: { bank: b.id }, rows, people: PEOPLE.has(b.type),
    extraMeta: { auto: { family: "bank", theme: b.theme, ents: [], kind: null, bank: { approved: false, exact: !!(b.facts && !b.facts.plus && !b.facts.page) || !!b.rule || !!b.byName, on: b.on || null, built: today, type: b.type, confirmed: both, unsure: rows.filter(r => r.c === "unsure").length, strict: rows.filter(r => r.c !== "both" && r.c !== "unsure").length, dropped: dropped.length + removed.length }, known: rows.filter(r => r.pv >= 250000).length } } });
  if (b.type === "plain") { tierRows(rows, model); row.answers = rows.map(r => [r.name, r.tier, ...r.al]); row.meta.model = model; }

  /* FIX: an Olímpico that was checked before stands as the first candidate, and stays if Claude is off, as long as the new list has it.
     (Not for lists built from exact records: there the records decide.) */
  const was = keep && (keep.answers.find(a => a[1] === 5) || [])[0];
  if (was && keep.check && keep.check.name === was && row.answers.some(a => a[0] === was)) { setStar(row, was); row.meta.starCheck = keep.check; }
  let star;
  try { star = await confirmStar(row); } catch (e) { return { ok: false, why: e.message }; }
  if (!star) log("  no Olímpico answer could be confirmed: saved without one (pick it in the Studio)");
  /* Yugo said yes to the bank's prompts in chat, so a prompt with a certain Olímpico goes straight into the bank.
     One without (or a recipe marked review: true) waits in the Studio for him. */
  row.meta.auto.bank.approved = !!star && !b.review;
  log(`  Olímpico: ${star || "none"} · tiers ${[1, 2, 3, 4, 5].map(t => row.answers.filter(a => a[1] === t).length).join("/")}`);
  if (onRow) onRow(row);
  /* FIX: the prompt keeps its day and place; one taken off the schedule goes back to the bank */
  if (keep && keep.status === "approved") {
    if (!star) return { ok: false, why: "no certain Olímpico, so the live prompt was left as it is" };
    row.status = "approved"; row.day = keep.day; row.slot = keep.slot;
    row.meta.auto = { ...keep.auto, ...row.meta.auto, fixed: today, bank: { ...row.meta.auto.bank, approved: true } };
  }
  if (!DRY) { const { error } = await sb.from("prompts").upsert(row); if (error) return { ok: false, why: "save failed: " + error.message }; }
  return { ok: true, n: rows.length, star: !!star };
}

async function main() {
  if (!KEY && !DRY) { pub("SUPABASE_SECRET_KEY isn't set."); process.exit(1); }
  if (!aiAvailable()) pub("ANTHROPIC_API_KEY isn't set: only prompts built from Wikipedia's records can be made.");
  const only = process.env.ONLY ? new Set(process.env.ONLY.split(",").map(s => s.trim())) : null;
  const { data: have, error } = await sb.from("prompts").select("id,status,day,slot,answers,auto:meta->auto,check:meta->starCheck").like("id", "bank-%");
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
      meta: { ...row.meta, plan: null, auto: { ...auto, bank: { ...bank, on: b.on } } } }).eq("id", b.id);
    exists.set(b.id, "draft"); held++;
  }
  if (held) pub(`Held ${held} scheduled prompt${held > 1 ? "s" : ""} back for ${held > 1 ? "their" : "its"} event day`);
  /* FIX=1 with ONLY: rebuild prompts in place, scheduled and played ones too (never one Yugo reviewed), to correct their answers */
  const FIX = !!process.env.FIX && !!only, rowOf = new Map((have || []).map(r => [r.id, r]));
  const todo = FIX ? BANK.filter(b => only.has(b.id) && !((rowOf.get(b.id) || {}).auto || {}).reviewed) : BANK.filter(b => (!only || only.has(b.id)) && (process.env.REBUILD ? exists.get(b.id) !== "approved" : !exists.has(b.id)));
  pub(`Prompt bank · ${BANK.length} recipes · ${exists.size} already built · building ${todo.length}${DRY ? " · DRY RUN" : ""}`);
  const results = []; let toldOff = false;
  for (const b of todo) {
    if (spent().usd > BUDGET - LEAVE) { pub(`Stopped: Claude spend this month $${spent().usd.toFixed(2)}, leaving $${LEAVE} for the autopilot. The next run carries on.`); break; }
    if (keyRejected() && !b.facts) { if (!toldOff) pub(`Claude is off: ${claudeOffReason()}. Only prompts built from Wikipedia's records are made this run.`); toldOff = true; continue; }
    let res;
    try { res = await buildOne(b, { keep: FIX ? rowOf.get(b.id) : null }); } catch (e) { res = { ok: false, why: "error: " + e.message }; }
    if (keyRejected() && !res.ok) continue;
    results.push([b, res]);
    pub(`${b.id} · ${res.ok ? `built, ${res.n} answers${res.star ? "" : ", no Olímpico yet"}` : "not built: " + res.why}`);
  }
  pub(`Built ${results.filter(([, r]) => r.ok).length} of ${results.length} · Claude spend this month $${spent().usd.toFixed(2)} · drafts are in the Studio`);
  if (PUBLIC) { const p = DRY ? null : await saveReport(sb, "bank"); pub(p ? `Full report (private): Supabase → Storage → reports → ${p}` : "Full report not saved."); }
}

if (process.argv[1] && import.meta.url === new URL("file://" + process.argv[1]).href) main().catch(async e => { console.error(e); pub("Failed. Details are in the private report."); if (PUBLIC && !DRY) await saveReport(sb, "bank-failed"); process.exit(1); });
