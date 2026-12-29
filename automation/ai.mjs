/* Claude in the autopilot, on a budget (default $4.50 a month, set LLM_BUDGET to change; the Anthropic console limit is the backstop).

   1. review()  Sonnet reads a prompt's answer list: flags answers that look wrong and names well-known correct answers that
                are missing (Haaland for "father was a pro"). Missing names are only added after they're found on Wikidata and
                pass the prompt's own checks; flagged ones are only removed when no two sources back them.
   2. recall()  Haiku estimates what share of players would give each answer; calibrate.mjs decides how much that counts.
   3. ideas()   Sonnet picks the most varied, fun prompt ideas for the coming days from the catalog, and may suggest new
                club pairs or star players, which still have to pass the normal data checks.
   Spend is tracked per calendar month in state/llm-spend.json (from the token counts the API returns).
   Nothing here runs without ANTHROPIC_API_KEY. */
import fs from "node:fs";
import { sleep, norm, LLM_FLOOR } from "./engine.mjs";

const KEY = () => process.env.ANTHROPIC_API_KEY;
export const MODELS = { review: process.env.OLIMPICO_REVIEW_MODEL || "claude-sonnet-5-5", recall: process.env.OLIMPICO_RECALL_MODEL || "claude-haiku-5-5", ideas: process.env.OLIMPICO_IDEAS_MODEL || "claude-sonnet-5-5" };
/* USD per million tokens [input, output] (Anthropic's list prices, prompts under 100k tokens) */
const PRICE = { "claude-haiku-5-5": [0.10, 0.50], "claude-sonnet-5-5": [2, 10], "claude-opus-5-5": [4, 20] };
const BUDGET = +(process.env.LLM_BUDGET || 4.5);
/* These newer models think before answering by default, and thinking is billed as output (and was eating the whole token
   allowance). The answers here are judgment calls, not puzzles, so thinking is switched off or to its lowest setting. */
const LIGHT = { "claude-haiku-5-5": { thinking: { type: "disabled" }, output_config: { effort: "low" } },
  "claude-sonnet-5-5": { thinking: { type: "between_tools" }, output_config: { effort: "low" } } };
const SPEND = process.env.LLM_SPEND_FILE || new URL("./state/llm-spend.json", import.meta.url).pathname;
const month = () => new Date().toISOString().slice(0, 7);
function spend() { try { const s = JSON.parse(fs.readFileSync(SPEND, "utf8")); return s.month === month() ? s : { month: month(), usd: 0, calls: 0 }; } catch { return { month: month(), usd: 0, calls: 0 }; } }
function record(model, usage) {
  const [pi, po] = PRICE[model] || PRICE["claude-sonnet-5-5"];
  const s = spend(); s.usd += ((usage.input_tokens || 0) * pi + (usage.output_tokens || 0) * po) / 1e6; s.calls++;
  fs.mkdirSync(new URL("./state/", import.meta.url).pathname, { recursive: true }); fs.writeFileSync(SPEND, JSON.stringify(s));
}
export function spent() { return spend(); }
function firstObject(t) {
  let depth = 0, inStr = false, esc = false;
  for (let i = 0; i < t.length; i++) {
    const c = t[i];
    if (inStr) { if (esc) esc = false; else if (c === "\\") esc = true; else if (c === '"') inStr = false; continue; }
    if (c === '"') inStr = true; else if (c === "{") depth++; else if (c === "}" && --depth === 0) return t.slice(0, i + 1);
  }
  return null;
}
/* set when Anthropic rejects the key (401/403): every Claude step is then off for the rest of the run, the Olímpico
   check falls back to the two-source rule, and the run's public summary says the key needs replacing */
let keyBad = false, offWhy = "";
export const keyRejected = () => keyBad;
export const claudeOffReason = () => offWhy;
export const available = () => !!KEY() && !keyBad;

/* one call; returns the parsed JSON object, or null (no key, over budget, or error) */
export async function ask(model, prompt, maxOut, why, { raw = false, effort = null, think = false } = {}) {
  if (!KEY() || keyBad) return null;
  const [pi, po] = PRICE[model] || PRICE["claude-sonnet-5-5"];
  const worst = (prompt.length / 3.5 * pi + maxOut * po) / 1e6;
  if (spend().usd + worst > BUDGET) { console.log(`  AI ${why} skipped: monthly budget ($${BUDGET}) reached`); return null; }
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const res = await fetch("https://api.anthropic.com/v1/messages", { method: "POST", signal: AbortSignal.timeout(180000),
        headers: { "x-api-key": KEY(), "anthropic-version": "2023-06-01", "content-type": "application/json" },
        /* think: for recalling facts, where answering straight away is what let wrong answers through */
        body: JSON.stringify({ model, max_tokens: maxOut, ...(think ? { output_config: { effort: effort || "medium" } } : LIGHT[model]), ...(effort && !think ? { output_config: { effort } } : {}), messages: [{ role: "user", content: prompt }] }) });
      if (res.status === 429 || res.status >= 500) { await sleep(10000 * (attempt + 1)); continue; }
      if (res.status === 401 || res.status === 403) { keyBad = true; offWhy = "Anthropic rejected the API key: replace the ANTHROPIC_API_KEY repository secret"; console.log(`  AI ${why}: Anthropic rejected the API key (${res.status}); Claude steps are off for this run`); return null; }
      const j = await res.json();
      /* out of credits: retrying can't help, so Claude is off for the run (the same fallback as a rejected key) */
      const em = (j.error && j.error.message) || "";
      if (!res.ok && /credit balance/i.test(em)) { keyBad = true; offWhy = "the Anthropic account is out of credits: add credits at console.anthropic.com (Plans & Billing)"; console.log(`  AI ${why}: ${offWhy}; Claude steps are off for this run`); return null; }
      /* the account's own monthly spend limit (console.anthropic.com → Settings → Limits) */
      if (!res.ok && /usage limit/i.test(em)) { keyBad = true; offWhy = "the Anthropic account reached its monthly spend limit: raise it at console.anthropic.com (Settings → Limits), or it resets on the 1st"; console.log(`  AI ${why}: ${offWhy}; Claude steps are off for this run`); return null; }
      if (!res.ok) throw new Error(j.error ? j.error.message : "HTTP " + res.status);
      if (j.usage) record(model, j.usage);
      const text = (j.content || []).filter(c => c.type === "text").map(c => c.text || "").join("");
      if (j.stop_reason === "max_tokens") console.log(`  AI ${why}: answer cut off at ${maxOut} tokens (using what arrived)`);
      if (raw) return text;
      const a = text.indexOf("{"), b = text.lastIndexOf("}");
      if (a < 0 || b <= a) { console.log(`  AI ${why}: no JSON in the reply (${j.stop_reason}): ${text.slice(0, 120)}`); return null; }   /* paid for: don't retry */
      try { return JSON.parse(text.slice(a, b + 1)); } catch (e) {
        /* the model sometimes adds a second object or a note after the JSON: read just the first complete object */
        const first = firstObject(text.slice(a));
        if (first) { try { return JSON.parse(first); } catch { /* fall through */ } }
        console.log(`  AI ${why}: unreadable JSON: ${e.message}`); return null;
      }
    } catch (e) { if (attempt === 2) { console.log(`  AI ${why} failed: ${e.message}`); return null; } await sleep(4000); }
  }
  return null;
}

export const AUDIENCE = "Olímpico is a daily soccer trivia game: players see a prompt and type ONE answer; rare correct answers score more. Players are mostly 16-40, many in the US, mostly following the Premier League, La Liga, Serie A, the Bundesliga, MLS and the USMNT.";
const listOf = rows => rows.map((r, i) => `${i + 1}. ${r.name}`).join("\n");

/* 1. wrong / missing answers. Returns { wrong: [row], missing: [name] } or null */
export async function review(question, hint, rows) {
  const j = await ask(MODELS.review, `${AUDIENCE}

Prompt: "${question}"${hint ? `\nHint shown to players: "${hint}"` : ""}

These are the accepted answers, built from Wikidata, Wikipedia and Transfermarkt:
${listOf(rows)}

Check the list for this exact prompt (including any year limit in it):
- "wrong": numbers of answers you are certain do NOT fit the prompt (wrong person, wrong club, clearly outside the years). If in any doubt, leave it out.
- "missing": up to 20 well-known correct answers that are NOT on the list, written as their usual English Wikipedia title. Only ones you're sure of.
- "difficulty": 1-10 for a typical player (1 = almost everyone gets one, 5 = most fans get one after a think, 8 = most fans give up, 10 = impossible).
- "fun": 1-10 (is it a satisfying, interesting prompt for these fans?).

Don't explain or go through the list in writing: reply with ONLY this JSON object and nothing before or after it:
{"wrong": [3, 17], "missing": ["Erling Haaland", "Timothy Weah"], "difficulty": 4, "fun": 7}`, 1600, "review");
  if (!j) return null;
  return { wrong: (j.wrong || []).map(n => rows[+n - 1]).filter(Boolean), missing: (j.missing || []).filter(x => typeof x === "string" && x.length > 2).slice(0, 20),
    difficulty: Number.isFinite(+j.difficulty) ? +j.difficulty : null, fun: Number.isFinite(+j.fun) ? +j.fun : null };
}

/* 1b. the Olímpico answer must be beyond doubt: Claude checks each candidate against the exact prompt and must be certain.
   The facts come before the verdict: asked for the verdict first, it said "yes" to Ziyech and Matić and only then looked for a
   reason (Dec 2026). context: reference text to go by (optional).
   Returns Map(name -> "yes" | "no" | "unsure"), or null if Claude isn't available. */
export async function verifyAnswers(question, hint, names, { context = "" } = {}) {
  if (!names.length) return new Map();
  if (!KEY() || keyBad) return null;
  for (let attempt = 0; attempt < 2; attempt++) {
    const m = await verifyOnce(question, hint, names, context);
    if (m) return m;
    if (keyBad) return null;   /* same as no Claude: the two-source rule decides */
  }
  if (spend().usd > BUDGET - 0.05) return null;   /* budget used up: same as no Claude */
  throw new Error("Claude's check of the Olímpico couldn't be read");
}
async function verifyOnce(question, hint, names, context) {
  const j = await ask(MODELS.review, `${AUDIENCE}

Prompt: "${question}"${hint ? `\nHint shown to players: "${hint}"` : ""}

Check each answer below against the prompt exactly as worded: every condition, club, country, position and year limit in it.
Each must be correct beyond any doubt, because one of them is shown to every player as the day's top answer.
${context ? `\nReference text (newer than your training data; being mentioned in it is not enough, it has to say the answer fits):\n${context}\n` : ""}
For each one, first write the facts that decide it, one for every condition: if the prompt needs two of something (two clubs, two
trophies), name both with their years. Then the verdict, which must follow from those facts:
- "yes": the facts you wrote meet every condition and you are certain of them.
- "no": a condition isn't met (you can only name one of the two clubs, it was a runner-up season, he had left by then), or this is a
  different person or thing, or the name is garbled.
- "unsure": you can't recall the facts with certainty.

${names.map((n, i) => `${i + 1}. ${n}`).join("\n")}

Reply with ONLY this JSON object: one entry per number, the facts in at most 18 words, then the verdict:
{"1": ["AC Milan 2003 and 2007, Real Madrid 1998", "yes"], "2": ["Chelsea 2021 only, no second club", "no"]}`, 400 + names.length * 90, "verify");
  if (!j) return null;
  const out = new Map();
  names.forEach((n, i) => { const v = j[String(i + 1)]; const verdict = String(Array.isArray(v) ? v[v.length - 1] : v || "").toLowerCase(); out.set(n, verdict === "yes" ? "yes" : verdict === "no" ? "no" : "unsure"); });
  return out;
}

/* 1c. proof from the answer's own article: Claude must quote the words that show it fits, and the quotes must really be there
   (checked here, not taken on trust). Returns true or false, or null if Claude isn't available. */
export const squash = t => norm(String(t)).replace(/\s+/g, " ");
export function quotesHold(quotes, text) {
  const T = squash(text), q = (quotes || []).map(squash).filter(Boolean);
  return q.length > 0 && q.every(x => x.length >= 8 && T.includes(x));
}
export async function provedBy(question, hint, name, text) {
  const j = await ask(MODELS.review, `${AUDIENCE}

Prompt: "${question}"${hint ? `\nHint shown to players: "${hint}"` : ""}
Answer to prove: ${name}

Text from this answer's own Wikipedia article:
${text}

Does this text prove that the answer fits every condition of the prompt? Go by the text alone, not by what you remember.
Copy the exact words that prove each condition (one short quote per condition, letter for letter from the text; for two clubs or two
trophies, one quote for each). If any condition isn't shown in the text, "proved" is false.
Reply with ONLY this JSON object: {"quotes": ["…", "…"], "proved": true}`, 500, "proof");
  if (!j) return null;
  return j.proved === true && quotesHold(j.quotes, text);
}

/* 2. share estimates (r.l, %) for every answer */
export async function recall(question, rows) {
  if (!rows.length) return { used: false };
  const j = await ask(MODELS.recall, `${AUDIENCE}

Prompt: "${question}"

Below are the correct answers (in no particular order). For each, estimate the percentage of players who would give it as their answer:
the first famous name that comes to mind, current stars, legends, and how strongly the person or thing is tied to this prompt.
Very obscure answers get small decimals (0.05). Values should add up to about 100.

${listOf(rows)}

Reply with only the numbers and percentages, comma-separated on one line, no other text: 1:22.5,2:0.4,3:0.05,...`, Math.min(12000, 200 + rows.length * 12), "rarity", { raw: true });
  if (!j) return { used: false };
  const got0 = new Map([...j.matchAll(/(\d+)\s*[:=]\s*(\d+(?:\.\d+)?)/g)].map(m => [+m[1], +m[2]]));
  if (got0.size < rows.length / 2) { console.log(`  AI rarity: only ${got0.size} of ${rows.length} answers rated, not used`); rows.forEach(r => { r.l = null; }); return { used: false }; }
  let got = 0;
  rows.forEach((r, i) => { const v = got0.get(i + 1); if (Number.isFinite(v) && v >= 0) { r.l = Math.max(LLM_FLOOR, Math.min(100, v)); got++; } else r.l = LLM_FLOOR; });
  return { used: true, rated: got, model: MODELS.recall };
}

/* 3. pick ideas for the coming days. options: [{ key, q }], recent: [question]. Returns { pick: [key], pairs: [[clubA, clubB]], stars: [name] } */
export async function ideas(options, recent, clubs) {
  const j = await ask(MODELS.ideas, `${AUDIENCE}

You're the editor. These prompts ran recently:
${recent.map(q => "- " + q).join("\n")}

Candidate prompts (key: question), already checked to have good answer data:
${options.map(o => `${o.key}: ${o.q}`).join("\n")}

1. "pick": the 14 keys you'd most like to run over the next two weeks: varied, fun, answerable by fans, not repetitive with the recent ones or each other.
2. "pairs": up to 4 pairs of clubs (from this list only: ${clubs.join(", ")}) with a famous link between them that would make a good "played for both" prompt.
3. "stars": up to 4 famous players (English Wikipedia title) with a long, well-known list of trophies, for "name a trophy X has won".

Reply with ONLY this JSON object, no explanation: {"pick": ["fun:...", "club:..."], "pairs": [["Arsenal", "Barcelona"]], "stars": ["Gareth Bale"]}`, 1200, "ideas");
  return j ? { pick: (j.pick || []).filter(k => typeof k === "string"), pairs: (j.pairs || []).filter(p => Array.isArray(p) && p.length === 2), stars: (j.stars || []).filter(s => typeof s === "string").slice(0, 4) } : null;
}

/* find Wikidata items for names Claude suggested (the prompt's own query then decides whether they count) */
export async function findItems(names) {
  const out = [];
  for (const n of names) {
    try {
      const r = await fetch(`https://www.wikidata.org/w/api.php?action=wbsearchentities&search=${encodeURIComponent(n)}&language=en&limit=3&format=json`, { headers: { "User-Agent": "OlimpicoPromptBot/1.0 (https://playolimpico.com)" }, signal: AbortSignal.timeout(20000) }).then(r => r.json());
      const hit = (r.search || []).find(h => norm(h.label) === norm(n)) || (r.search || [])[0];
      if (hit) out.push(hit.id);
      await sleep(300);
    } catch { /* skip */ }
  }
  return out;
}
