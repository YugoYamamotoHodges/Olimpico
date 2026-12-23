/* The Olímpico check, shared by the autopilot (fill.mjs) and the prompt bank (bankbuild.mjs). */
import { starCandidates, setStar } from "./engine.mjs";
import { verifyAnswers } from "./ai.mjs";

/* The Olímpico (the one starred answer every player sees as the day's best) must be correct beyond doubt:
   only answers both sources agree on (when a second source was checked), with no doubt flags, that Claude is certain
   fit the prompt exactly. The rarest such answer wins. Returns the starred name, or null if none could be confirmed
   (then the prompt isn't scheduled). */
export async function confirmStar(row) {
  const cur = (row.answers.find(a => a[1] === 5) || [])[0] || null;
  if (cur && row.meta && row.meta.starCheck && row.meta.starCheck.name === cur) return cur;
  /* Yugo checked this prompt in the Studio (or approved it into the bank): his Olímpico stands */
  const auto = (row.meta && row.meta.auto) || row.auto || {};
  if (cur && (auto.reviewed || (auto.bank && auto.bank.approved))) return cur;
  let cands = starCandidates(row);
  if (cur && cands.includes(cur)) cands = [cur, ...cands.filter(n => n !== cur)];
  if (!cands.length) return null;
  const v = await verifyAnswers(row.q, row.hint, cands);   /* throws if Claude's reply can't be read: caller leaves the row as it was */
  let pick = null, by = "";
  if (v) { pick = cands.find(n => v.get(n) === "yes") || null; by = "Claude + sources"; }
  else {
    /* Claude unavailable (no key or monthly budget used): only an answer two independent sources agree on */
    const both = new Set(((row.meta && row.meta.rows) || []).filter(m => m.c === "both").map(m => m.n));
    pick = cands.find(n => both.has(n)) || null; by = "two sources";
  }
  setStar(row, pick);
  row.meta = { ...(row.meta || {}), starCheck: pick ? { name: pick, by, at: new Date().toISOString() } : null };
  return pick;
}
