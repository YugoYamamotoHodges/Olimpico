/* Picks which prompts go on which day. Pure logic (no network), so it can be tested offline.

   Each day aims for this mix of 7:
     4–5 from the prompt bank (Yugo's approved prompts, bank.mjs), and the rest from the templates:
     fun first, then club / national team / two-club link / manager-award-trophy
   (with no approved bank prompts left, the old mix: 2 fun · 1 club · 1 national team · 1 two-club link · 1 extra · 1 spare)
   and never repeats: the same club or country stays out for a few days either side,
   and the same kind of fun prompt (birthdays, birthplaces, "club names with…") is spread out. */
import { FUN_KINDS } from "./catalog.mjs";

export const CAP = { fun: 3, club: 2, nation: 2, pair: 2, manager: 1, award: 1, trophy: 1, classic: 7, custom: 2, bank: 5 };
export const ENT_GAP = 4;   /* days a club/country must rest before it appears again */
export const KIND_GAP = 3;  /* days between two fun prompts of the same kind */

const DAY = 864e5;
const keyToUTC = k => { const [y, m, d] = k.split("-").map(Number); return Date.UTC(y, m - 1, d); };
export const addDays = (k, n) => new Date(keyToUTC(k) + n * DAY).toISOString().slice(0, 10);
export const daysBetween = (a, b) => Math.round((keyToUTC(b) - keyToUTC(a)) / DAY);
export function etToday(d = new Date()) { return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(d); }

/* describe any stored prompt (made by hand, by the Studio, or by this job) in planner terms */
export function describe(row) {
  const auto = row.auto || {};
  const t = row.template, p = row.params || {};
  const family = auto.family || ({ club_players: "club", two_clubs: "pair", nation_position: "nation", managers: "manager", award: "award", fun: "fun", builtin: "classic" })[t] || "custom";
  const ents = auto.ents || [p.a && p.a.id, p.b && p.b.id].filter(x => x && /^Q\d+$/.test(x));
  const kind = family === "fun" ? (auto.kind || FUN_KINDS[row.id] || row.id) : null;
  return { family, ents, kind, theme: auto.theme || null, on: (auto.bank && auto.bank.on) || null };
}

/* Is this idea allowed on `day`, given everything already placed (approved or planned) nearby? */
export function allowed(idea, day, placed, cap = CAP, entGap = ENT_GAP, kindGap = KIND_GAP) {
  if (idea.on && idea.on !== day) return false;   /* an event prompt (Christmas, a final…) only on its own day */
  const sameDay = placed.filter(x => x.day === day);
  const famCount = sameDay.filter(x => x.family === idea.family).length;
  if (famCount >= (cap[idea.family] ?? 2)) return false;
  /* bank prompts: at most one of a theme on a day (two badge prompts on one day feel the same) */
  if (idea.theme && sameDay.some(x => x.theme === idea.theme)) return false;
  for (const x of placed) {
    const gap = Math.abs(daysBetween(x.day, day));
    if (idea.ents && idea.ents.some(e => x.ents.includes(e)) && gap < entGap) return false;
    if (idea.kind && x.kind === idea.kind && gap < kindGap) return false;
  }
  return true;
}

/* order families for the next pick on a day: biggest shortfall against the target mix first.
   Manager, award and trophy prompts share one "extra" place in the mix. */
const EXTRA = ["manager", "award", "trophy"];
export function familyOrder(day, placed, rand = Math.random) {
  const sameDay = placed.filter(x => x.day === day);
  const count = f => sameDay.filter(x => (f === "extra" ? EXTRA.includes(x.family) : x.family === f)).length;
  /* the bank's 4.5 puts it first until 4 are in, then usually behind a template prompt, so days get 4 or 5 */
  const target = { bank: 4.5, fun: 2, club: 1, nation: 1, pair: 1, extra: 1 };
  /* once fun has its 2, it's the last choice for the spare slot: fun kinds need rest days, so spending them here starves tomorrow */
  const score = f => target[f] - count(f) + rand() * 0.5 - (f === "fun" && count(f) >= target.fun ? 0.6 : 0);
  const order = Object.keys(target).map(f => [f, score(f)]).sort((a, b) => b[1] - a[1]).map(x => x[0]);
  const extra = EXTRA.slice().sort(() => rand() - 0.5);
  return order.flatMap(f => (f === "extra" ? extra : [f]));
}

/* Fill one day. `build(idea)` returns { ok, spec, rows, diff } (does the network work);
   `pool` maps family -> ideas not yet used. Returns the accepted builds. */
export async function fillDay(day, open, placed, pool, build, { rand = Math.random, onSkip = () => {} } = {}) {
  const accepted = [];
  let guard = 0;
  while (accepted.length < open && guard++ < 60) {
    /* the day's event prompts first */
    let picked = (pool.bank || []).find(i => !i.dead && i.on === day && allowed(i, day, placed)) || null;
    if (!picked) for (const fam of familyOrder(day, placed, rand)) {
      const options = (pool[fam] || []).filter(i => !i.dead && allowed(i, day, placed));
      if (options.length) {
        /* Claude's picks first; otherwise pick a kind first, then an idea, so big kinds (hundreds of letter or decade ideas) don't crowd out the rest */
        const favs = options.filter(i => i.ai);
        if (favs.length) { picked = favs[Math.floor(rand() * favs.length)]; break; }
        const kinds = [...new Set(options.map(i => i.kind || ""))];
        const kind = kinds[Math.floor(rand() * kinds.length)];
        const pool2 = options.filter(i => (i.kind || "") === kind);
        picked = pool2[Math.floor(rand() * pool2.length)]; break;
      }
    }
    if (!picked) {
      /* the club / national-team / two-club ideas can run out: then fun prompts (there are hundreds) fill the rest of the day
         rather than leaving it short, still never two of the same kind close together */
      /* filling the gaps: the same club may come back after 2 days, the same kind of prompt the next day (never the same day) */
      const more = (pool.fun || []).filter(i => !i.dead && allowed(i, day, placed, { ...CAP, fun: 7 }, 2, 1));
      if (more.length) {
        const kinds = [...new Set(more.map(i => i.kind || ""))];
        const kind = kinds[Math.floor(rand() * kinds.length)];
        const pool2 = more.filter(i => (i.kind || "") === kind);
        picked = pool2[Math.floor(rand() * pool2.length)];
      }
    }
    if (!picked) break; /* nothing left that fits this day */
    const res = await build(picked);
    picked.dead = true; /* used or failed: either way don't try it again this run */
    if (!res.ok) { onSkip(picked, res.reason, res); continue; }
    const item = { day, family: picked.family, ents: res.spec.ents || [], kind: picked.kind || null, theme: picked.theme || null };
    placed.push(item); accepted.push({ ...res, idea: picked, item });
  }
  return accepted;
}
