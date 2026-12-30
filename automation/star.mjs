/* The Olímpico check, shared by the autopilot (fill.mjs) and the prompt bank (bankbuild.mjs). */
import { starCandidates, setStar } from "./engine.mjs";
import { verifyAnswers, provedBy } from "./ai.mjs";
import { articleText, titleOf } from "./wiki.mjs";

/* raised when the check gets stricter: an Olímpico confirmed by an older version is checked again before its day */
export const STAR_CHECK = 2;
const MAX_PROOFS = 4;

/* The part of an article that can prove an answer: its opening, its Honours section, and lines with the prompt's own words. */
export function proofText(text, question, max = 6000) {
  const STOP = new Set("name player players club that with from have played scored name's their since last been won different footballer football team someone answer whose also".split(" "));
  const words = [...new Set(question.toLowerCase().match(/[a-zà-ÿ0-9]{4,}/g) || [])].filter(w => !STOP.has(w));
  const at = text.search(/^=+\s*Honou?rs/mi), honours = at >= 0 ? text.slice(at, at + 2600) : "";
  const intro = text.slice(0, 1400), rest = [];
  let n = intro.length + honours.length;
  for (const l of text.slice(1400, at >= 0 ? at : undefined).split(/\n|(?<=\.)\s+(?=[A-Z])/)) {
    if (l.length < 25 || l.length > 600 || !words.some(w => l.toLowerCase().includes(w))) continue;
    if (n + l.length > max) break;
    rest.push(l); n += l.length;
  }
  return [intro, ...rest, honours].filter(Boolean).join("\n");
}

/* The Olímpico (the one starred answer every player sees as the day's best) must be correct beyond doubt:
   only answers both sources agree on (when a second source was checked), with no doubt flags, that Claude is certain
   fit the prompt exactly. Unless two independent databases agree (the club and national-team templates), it must also be proved
   by its own Wikipedia article, with quotes that are checked against the page: Claude's word alone was wrong for 2 of the
   20 bank prompts played in December 2026. The rarest such answer wins. Returns the starred name, or null if none could be
   confirmed (then the prompt isn't scheduled). */
export async function confirmStar(row, { textOf = articleText } = {}) {
  const cur = (row.answers.find(a => a[1] === 5) || [])[0] || null;
  const check = row.meta && row.meta.starCheck;
  if (cur && check && check.name === cur && (check.v || 1) >= STAR_CHECK) return cur;
  /* Yugo checked this prompt in the Studio: his Olímpico stands. (Being in the bank isn't enough: that happens by itself.) */
  const auto = (row.meta && row.meta.auto) || row.auto || {};
  if (cur && auto.reviewed) return cur;
  let cands = starCandidates(row);
  if (cur && cands.includes(cur)) cands = [cur, ...cands.filter(n => n !== cur)];
  if (!cands.length) return null;
  const metaOf = new Map(((row.meta && row.meta.rows) || []).map(m => [m.n, m]));
  const bank = auto.family === "bank" ? auto.bank || {} : null;
  /* no proof needed: two databases agree, or the bank built the list from Wikipedia's own records or the name itself is the answer */
  const sure = n => (metaOf.get(n) || {}).c === "both" && (!bank || !!bank.exact);
  const v = await verifyAnswers(row.q, row.hint, cands);   /* throws if Claude's reply can't be read: caller leaves the row as it was */
  let pick = null, by = "";
  /* Claude is off and an earlier check passed this one: leave it, to be checked again when Claude is back */
  if (!v && cur && check && check.name === cur) return cur;
  if (v) {
    let tried = 0;
    for (const n of cands.filter(n => v.get(n) === "yes")) {
      const art = (metaOf.get(n) || {}).a;
      if (sure(n)) { pick = n; by = "Claude + sources"; break; }
      if (!art) { if (!bank || bank.type === "plain") { pick = n; by = "Claude"; break; } continue; }   /* plain words have no article */
      if (tried++ >= MAX_PROOFS) break;
      const text = await textOf(titleOf(art)); if (!text) continue;
      const ok = await provedBy(row.q, row.hint, n, proofText(text, row.q));
      if (ok === null && cur && check && check.name === cur) return cur;   /* Claude went off half-way */
      if (ok) { pick = n; by = "Claude + article"; break; }
    }
  } else {
    /* Claude unavailable (no key or monthly budget used): only an answer two independent sources agree on */
    pick = cands.find(sure) || null; by = "two sources";
  }
  setStar(row, pick);
  row.meta = { ...(row.meta || {}), starCheck: pick ? { name: pick, by, v: STAR_CHECK, at: new Date().toISOString() } : null };
  return pick;
}

/* is this event prompt planned for a day that isn't its own? */
export function offDay(row) {
  const m = row.meta || {}, on = m.auto && m.auto.bank && m.auto.bank.on;
  return !!(on && m.plan && m.plan.day && m.plan.day !== on);
}
