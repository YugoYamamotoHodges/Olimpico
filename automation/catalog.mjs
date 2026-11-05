/* Every prompt idea the automation can build. Each idea belongs to a family (used to mix each day)
   and, for fun ones, a "kind" (so two birthday prompts or two birthplace prompts never land close together).
   Ideas are only ever used once: a prompt's id is fixed, and ids already in the database are skipped. */
import { has, IS_PLAYER, NOT_WOMEN, POSITIONS, sparql } from "./engine.mjs";

/* Well-known clubs, pinned to their Wikidata ids (checked by hand; name search picked women's, futsal and U-23 teams).
   "Name a player who has played for …" uses all of them; "… has managed …" uses those marked m. */
const CLUBS = [
  ["Manchester United", "Q18656", "m"], ["Liverpool", "Q1130849", "m"], ["Arsenal", "Q9617", "m"], ["Chelsea", "Q9616", "m"],
  ["Tottenham Hotspur", "Q18741", "m"], ["Manchester City", "Q50602", "m"], ["Newcastle United", "Q18716", "m"], ["Aston Villa", "Q18711", "m"],
  ["Everton", "Q5794", "m"], ["West Ham United", "Q18747", "m"], ["Leeds United", "Q1128631", "m"], ["Leicester City", "Q19481", "m"],
  ["Real Madrid", "Q8682", "m"], ["Barcelona", "Q7156", "m"], ["Atlético Madrid", "Q8701", "m"], ["Sevilla", "Q10329", "m"], ["Valencia", "Q10333", "m"],
  ["Bayern Munich", "Q15789", "m"], ["Borussia Dortmund", "Q41420", "m"], ["Bayer Leverkusen", "Q104761", "m"],
  ["Juventus", "Q1422", "m"], ["AC Milan", "Q1543", "m"], ["Inter Milan", "Q631", "m"], ["Napoli", "Q2641", "m"], ["Roma", "Q2739", "m"], ["Lazio", "Q2609", ""],
  ["Paris Saint-Germain", "Q483020", "m"], ["Marseille", "Q132885", "m"], ["Lyon", "Q704", "m"],
  ["Ajax", "Q81888", "m"], ["Benfica", "Q131499", "m"], ["Porto", "Q128446", "m"], ["Sporting CP", "Q75729", ""], ["Celtic", "Q19593", "m"], ["Rangers", "Q19597", "m"],
  ["LA Galaxy", "Q204357", ""], ["Inter Miami", "Q16844931", ""], ["New York Red Bulls", "Q204220", ""], ["Seattle Sounders", "Q632511", ""],
];
const C = Object.fromEntries(CLUBS.map(([label, id]) => [label, { id, label }]));

/* Pairs people actually know links between: rivals who crossed the divide, and famous transfer routes */
const PAIRS = [
  ["Barcelona", "Real Madrid"], ["Manchester United", "Manchester City"], ["Liverpool", "Everton"], ["Arsenal", "Tottenham Hotspur"],
  ["AC Milan", "Inter Milan"], ["Celtic", "Rangers"], ["Juventus", "Inter Milan"], ["Juventus", "AC Milan"], ["Real Madrid", "Atlético Madrid"],
  ["Bayern Munich", "Borussia Dortmund"], ["Benfica", "Porto"], ["Paris Saint-Germain", "Marseille"], ["Roma", "Lazio"],
  ["Liverpool", "Manchester United"], ["Chelsea", "Arsenal"], ["Chelsea", "Tottenham Hotspur"], ["Arsenal", "Manchester United"],
  ["Real Madrid", "Manchester United"], ["Barcelona", "Arsenal"], ["Chelsea", "AC Milan"], ["Real Madrid", "Paris Saint-Germain"],
  ["Ajax", "Barcelona"], ["Liverpool", "Real Madrid"], ["Chelsea", "Real Madrid"], ["Barcelona", "Paris Saint-Germain"], ["Inter Miami", "Barcelona"],
  ["LA Galaxy", "Tottenham Hotspur"], ["LA Galaxy", "Manchester United"], ["Juventus", "Real Madrid"], ["Bayern Munich", "Real Madrid"],
  ["Manchester City", "Barcelona"], ["Liverpool", "Chelsea"], ["Newcastle United", "Liverpool"], ["Everton", "Manchester United"],
  ["Inter Milan", "Chelsea"], ["Benfica", "Real Madrid"], ["Sporting CP", "Manchester United"], ["Atlético Madrid", "Chelsea"],
];

/* National teams people follow (the difficulty check drops any position that's too obscure) */
const COUNTRIES = [["Q155", "Brazil"], ["Q414", "Argentina"], ["Q21", "England"], ["Q142", "France"], ["Q183", "Germany"], ["Q29", "Spain"],
  ["Q38", "Italy"], ["Q55", "the Netherlands"], ["Q45", "Portugal"], ["Q30", "the United States"], ["Q96", "Mexico"], ["Q31", "Belgium"],
  ["Q224", "Croatia"], ["Q77", "Uruguay"], ["Q739", "Colombia"], ["Q22", "Scotland"]];

/* Individual awards (ids checked on Wikidata): "Name a winner of …" */
const AWARDS = [["Q1188692", "the Premier League Player of the Season award"], ["Q621867", "the PFA Players' Player of the Year award"],
  ["Q1750244", "the FWA Footballer of the Year award"], ["Q1588911", "the Golden Boy award"], ["Q233454", "the European Golden Shoe"],
  ["Q616031", "the FIFA Puskás Award (goal of the year)"], ["Q28156245", "The Best FIFA Men's Player award"], ["Q72092894", "the Yashin Trophy"],
  ["Q260117", "UEFA's Men's Player of the Year award"], ["Q387787", "the African Footballer of the Year award"], ["Q94494", "the MLS MVP award"],
  ["Q83710", "the Golden Foot"]];

/* Club trophies not already covered by the built-in prompts (ids checked on Wikidata) */
const TROPHIES = [["Q11152", "the EFL Cup (League Cup)"], ["Q483794", "the Copa del Rey"], ["Q150880", "the DFB-Pokal"],
  ["Q212412", "the Coupe de France"], ["Q308822", "the Scottish Cup"], ["Q577698", "the MLS Cup"], ["Q27192", "the U.S. Open Cup"],
  ["Q223366", "the FIFA Club World Cup"], ["Q40241", "the UEFA Cup Winners' Cup"], ["Q484028", "the UEFA Super Cup"],
  ["Q60585", "the Copa Sudamericana"], ["Q13394", "Ligue 1"]];

/* ---------- fun ideas: creative, still built from Wikidata so every answer is checked ---------- */
const MEN = "FILTER NOT EXISTS { ?item wdt:P21 wd:Q6581072 }";
const FOOTBALLER = "?item wdt:P106 wd:Q937857 .";
const INTL = `?item wdt:P54 ?ntx . ?ntx wdt:P31 wd:Q135408445 . ${MEN}`;
const fame = n => `?item wikibase:sitelinks ?slx . FILTER(?slx >= ${n})`;
const bday = (m, d) => `?item wdt:P54 ?ntx . ?ntx wdt:P31 wd:Q135408445 .\n  ?item p:P569/psv:P569 ?dv . ?dv wikibase:timeValue ?dob ; wikibase:timePrecision 11 . FILTER(MONTH(?dob) = ${m} && DAY(?dob) = ${d})`;
const bornIn = city => `?item wdt:P19 ?pob . ?pob wdt:P131* wd:${city} . ${FOOTBALLER}`;
const ukClubWord = w => `?item wdt:P31 wd:Q476028 ; wdt:P17 wd:Q145 ; rdfs:label ?cl . FILTER(LANG(?cl) = "en" && CONTAINS(?cl, "${w}") && !REGEX(?cl, "Women|Ladies|L\\\\.F\\\\.C|W\\\\.F\\\\.C|Reserves|U2[0-9]|U1[0-9]|Academy|Girls"))`;
const anyClubWord = (w, n) => `?item wdt:P31 wd:Q476028 ; rdfs:label ?cl . FILTER(LANG(?cl) = "en" && REGEX(?cl, "${w}") && !REGEX(?cl, "Women|Ladies|Femen|Reserves|U2[0-9]|U1[0-9]|U-?2[0-3]|Academy|Girls| B$| II$"))\n  ${fame(n)}`;
/* p:P115/ps:P115 reads every home-ground statement, so former grounds (White Hart Lane, Highbury) count too */
const groundWord = w => `?tm p:P115/ps:P115 ?item ; wdt:P641 wd:Q2736 . ?item wdt:P17 wd:Q145 ; rdfs:label ?gl . FILTER(LANG(?gl) = "en" && CONTAINS(?gl, "${w}"))`;
const job = q => `${FOOTBALLER}\n  ?item wdt:P106 wd:${q} .`;
const tall = (op, m) => `${FOOTBALLER}\n  ?item p:P2048/psn:P2048/wikibase:quantityAmount ?ht . FILTER(?ht ${op} ${m})`;

const FUN = {
  politician: { kind: "job", q: "Name a footballer who also went into politics", hint: "Players Wikidata also lists as politicians. Any country, any era.", core: job("Q82955"), post: MEN },
  actor: { kind: "job", q: "Name a footballer who has also worked as an actor", hint: "Players Wikidata also lists as actors. Cameos count.", core: job("Q33999"), post: MEN },
  singer: { kind: "job", q: "Name a footballer who has also released music", hint: "Players Wikidata also lists as singers or musicians.", core: `${FOOTBALLER}\n  VALUES ?mus { wd:Q177220 wd:Q639669 wd:Q2252262 } ?item wdt:P106 ?mus .`, post: MEN },
  father: { kind: "family", q: "Name an international footballer whose father also played professionally", hint: "Men's senior internationals whose dad was a pro too.", core: `${FOOTBALLER}\n  ?item wdt:P22 ?fa . ?fa wdt:P106 wd:Q937857 .`, post: INTL },
  brother: { kind: "family", q: "Name an international footballer whose brother also played professionally", hint: "Men's senior internationals with a brother who was a pro too.", core: `${FOOTBALLER}\n  ?item wdt:P3373 ?sib . ?sib wdt:P106 wd:Q937857 ; wdt:P21 wd:Q6581097 .`, post: INTL },
  knight: { kind: "honour", q: "Name a footballer who has been knighted", hint: "Sir … Players knighted in the UK honours, including managers who played.", core: `${FOOTBALLER}\n  ?item wdt:P166 wd:Q833163 .`, post: MEN, min: 8, minKnown: 6 },
  tall: { kind: "height", q: "Name an international footballer who is 1.96 m (6 ft 5 in) or taller", hint: "Men's senior internationals. Height as listed on Wikidata.", core: tall(">=", 1.96), post: INTL },
  short: { kind: "height", q: "Name an international footballer who is 1.65 m (5 ft 5 in) or shorter", hint: "Men's senior internationals. Height as listed on Wikidata.", core: tall("<=", 1.65), post: INTL },
  "bday-xmas": { kind: "bday", q: "Name an international footballer born on Christmas Day", hint: "Men's senior internationals, any country, born 25 December.", core: bday(12, 25), post: MEN },
  "bday-ny": { kind: "bday", q: "Name an international footballer born on New Year's Day", hint: "Men's senior internationals, any country, born 1 January.", core: bday(1, 1), post: MEN },
  "bday-val": { kind: "bday", q: "Name an international footballer born on Valentine's Day", hint: "Men's senior internationals, any country, born 14 February.", core: bday(2, 14), post: MEN },
  "bday-hallo": { kind: "bday", q: "Name an international footballer born on Halloween", hint: "Men's senior internationals, any country, born 31 October.", core: bday(10, 31), post: MEN },
  "bday-july4": { kind: "bday", q: "Name an international footballer born on the Fourth of July", hint: "Men's senior internationals, any country, born 4 July.", core: bday(7, 4), post: MEN },
  "born-london": { kind: "born", q: "Name an international footballer born in London", hint: "Men's senior internationals for any country.", core: bornIn("Q84"), post: INTL },
  "born-manchester": { kind: "born", q: "Name an international footballer born in Manchester", hint: "City of Manchester. Men's senior internationals for any country.", core: bornIn("Q18125"), post: INTL },
  "born-liverpool": { kind: "born", q: "Name an international footballer born in Liverpool", hint: "City of Liverpool. Men's senior internationals for any country.", core: bornIn("Q24826"), post: INTL },
  "born-glasgow": { kind: "born", q: "Name an international footballer born in Glasgow", hint: "Men's senior internationals for any country.", core: bornIn("Q4093"), post: INTL },
  "born-paris": { kind: "born", q: "Name an international footballer born in Paris", hint: "City of Paris. Men's senior internationals for any country.", core: bornIn("Q90"), post: INTL },
  "born-amsterdam": { kind: "born", q: "Name an international footballer born in Amsterdam", hint: "Men's senior internationals for any country.", core: bornIn("Q727"), post: INTL },
  "born-lisbon": { kind: "born", q: "Name an international footballer born in Lisbon", hint: "Men's senior internationals for any country.", core: bornIn("Q597"), post: INTL },
  "born-madrid": { kind: "born", q: "Name an international footballer born in Madrid", hint: "Men's senior internationals for any country.", core: bornIn("Q2807"), post: INTL },
  "born-barcelona": { kind: "born", q: "Name an international footballer born in Barcelona", hint: "City of Barcelona. Men's senior internationals for any country.", core: bornIn("Q1492"), post: INTL },
  "born-rome": { kind: "born", q: "Name an international footballer born in Rome", hint: "Men's senior internationals for any country.", core: bornIn("Q220"), post: INTL },
  "born-rio": { kind: "born", q: "Name an international footballer born in Rio de Janeiro", hint: "Men's senior internationals for any country.", core: bornIn("Q8678"), post: INTL },
  "born-saopaulo": { kind: "born", q: "Name an international footballer born in São Paulo", hint: "City of São Paulo. Men's senior internationals for any country.", core: bornIn("Q174"), post: INTL },
  "born-ba": { kind: "born", q: "Name an international footballer born in Buenos Aires", hint: "City of Buenos Aires. Men's senior internationals for any country.", core: bornIn("Q1486"), post: INTL },
  "born-nyc": { kind: "born", q: "Name a pro footballer born in New York City", hint: "Any of the five boroughs. Men and women, any era.", core: bornIn("Q60"), post: "" },
  "born-la": { kind: "born", q: "Name a pro footballer born in Los Angeles", hint: "City of Los Angeles. Men and women, any era.", core: bornIn("Q65"), post: "" },
  "club-rovers": { kind: "clubword", q: "Name a British club with “Rovers” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Rovers"), post: "" },
  "club-wanderers": { kind: "clubword", q: "Name a British club with “Wanderers” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Wanderers"), post: "" },
  "club-athletic": { kind: "clubword", q: "Name a British club with “Athletic” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Athletic"), post: "" },
  "club-albion": { kind: "clubword", q: "Name a British club with “Albion” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Albion"), post: "" },
  "club-county": { kind: "clubword", q: "Name a British club with “County” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("County"), post: "" },
  "club-real": { kind: "clubword", q: "Name a club with “Real” in its name", hint: "Any country. Real Madrid is the easy one.", core: anyClubWord("^Real ", 8), post: "" },
  "club-inter": { kind: "clubword", q: "Name a club with “Inter” in its name", hint: "Any country. As a word, so Internacional counts too.", core: anyClubWord("(^| )Inter", 8), post: "" },
  "club-sporting": { kind: "clubword", q: "Name a club with “Sporting” in its name", hint: "Any country, any level.", core: anyClubWord("Sporting", 8), post: "" },
  "club-dynamo": { kind: "clubword", q: "Name a club with “Dynamo” or “Dinamo” in its name", hint: "Any country. Either spelling counts.", core: anyClubWord("D[iy]namo", 8), post: "" },
  "club-olympique": { kind: "clubword", q: "Name a club with “Olympique” or “Olympiacos” in its name", hint: "Any country.", core: anyClubWord("Olympi(que|acos|akos)", 6), post: "" },
  "ground-park": { kind: "groundword", q: "Name a British football ground with “Park” in its name", hint: "Grounds in the UK used by a football club, past or present. Villa Park is a start.", core: groundWord("Park"), post: "" },
  "ground-road": { kind: "groundword", q: "Name a British football ground with “Road” in its name", hint: "Grounds in the UK used by a football club.", core: groundWord("Road"), post: "" },
  "ground-lane": { kind: "groundword", q: "Name a British football ground with “Lane” in its name", hint: "Grounds in the UK used by a football club, past or present.", core: groundWord("Lane"), post: "", min: 6, minKnown: 5 },
  "club-old": { kind: "history", q: "Name a football club founded before 1880", hint: "Any country. Founding year as listed on Wikidata.", core: `?item wdt:P31 wd:Q476028 ; wdt:P571 ?inc . FILTER(YEAR(?inc) < 1880)\n  ${fame(10)}`, post: "" },
  "stadium-70k": { kind: "ground", q: "Name a football stadium that holds 70,000 or more", hint: "Grounds used by football teams. Capacity as listed on Wikidata.", core: `?tm p:P115/ps:P115 ?item ; wdt:P641 wd:Q2736 . ?item wdt:P1083 ?cap . FILTER(?cap >= 70000)`, post: "" },
};

/* ---------- the catalog ---------- */
export function allIdeas() {
  const ideas = [];
  for (const [label, id] of CLUBS) { const a = { id, label }; ideas.push({ family: "club", key: "club:" + id, make: async () => ({
    id: "club-" + id.toLowerCase(), ents: [id], q: `Name a player who has played for ${label}`, hint: "Men's first team, any era. Loans count.", tpl: "club_players", params: { tpl: "club_players", a },
    cond: `${has("P54", "wd:" + id, 1)}\n  ${IS_PLAYER}\n  ${NOT_WOMEN}`, apps: ["1"], min: 30, minKnown: 15 }) }); }
  for (const [label, id, m] of CLUBS) { if (!m) continue; const a = { id, label }; ideas.push({ family: "manager", key: "mgr:" + id, make: async () => ({
    id: "mgr-" + id.toLowerCase(), ents: [id], q: `Name someone who has managed ${label}`, hint: "Head coaches only, permanent or caretaker. Any era.", tpl: "managers", params: { tpl: "managers", a },
    cond: `__MANAGERS_${id}__`, min: 10, minKnown: 6 }) }); }
  for (const [n1, n2] of PAIRS) { const a = C[n1], b = C[n2]; if (!a || !b) throw new Error("unknown club in PAIRS: " + (a ? n2 : n1)); ideas.push({ family: "pair", key: `pair:${a.id}|${b.id}`, make: async () => {
    const [x, y] = [a, b].sort((m, n) => m.id.localeCompare(n.id));
    return { id: `both-${x.id}-${y.id}`.toLowerCase(), ents: [a.id, b.id], q: `Name a player who has played for both ${a.label} and ${b.label}`, hint: "Men's first teams, any era. Loans count.", tpl: "two_clubs", params: { tpl: "two_clubs", a, b },
      cond: `${has("P54", "wd:" + a.id, 1)}\n  ${has("P54", "wd:" + b.id, 2)}\n  ${IS_PLAYER}\n  ${NOT_WOMEN}`, apps: ["1", "2"], min: 8, minKnown: 6 };
  } }); }
  for (const [cid, label] of COUNTRIES) for (const pos of Object.keys(POSITIONS)) ideas.push({ family: "nation", key: `nat:${cid}:${pos}`, make: async () => ({
    id: `natpos-${cid}-${pos}`.toLowerCase(), ents: [cid], q: `Name a ${POSITIONS[pos]} who has played for ${label}`, hint: "Men's senior national team. Youth caps don't count.", tpl: "nation_position", params: { tpl: "nation_position", a: { id: cid, label }, pos },
    cond: `__SENIOR_NT_${cid}_1__\n  ${IS_PLAYER}\n  ${NOT_WOMEN}\n  __POS_${pos}__`, apps: ["1"], min: 20, minKnown: 8 }) });
  for (const [id, phrase] of AWARDS) ideas.push({ family: "award", key: "award:" + id, make: async () => ({
    id: "award-" + id.toLowerCase(), ents: [id], q: `Name a winner of ${phrase}`, hint: "Any year.", tpl: "award", params: { tpl: "award", a: { id, label: phrase } },
    cond: has("P166", "wd:" + id, 1), min: 15, minKnown: 6 }) }); /* Wikidata misses winners on small award lists, so need 15+ */
  for (const [id, phrase] of TROPHIES) { const cond = `?ed wdt:P3450 wd:${id} ; wdt:P1346 ?item . ?item wdt:P31/wdt:P279* wd:Q476028 .`; ideas.push({ family: "trophy", key: "trophy:" + id, make: async () => ({
    id: "won-" + id.toLowerCase(), ents: [id], q: `Name a club that has won ${phrase}`, hint: "Every edition. Clubs, past or present.", tpl: "custom", params: { tpl: "custom", cond },
    cond, min: 8, minKnown: 5,
    /* only use a trophy if Wikidata knows the winner of nearly every edition, so no real winner is missing */
    precheck: async () => {
      const cov = await sparql(`SELECT (COUNT(DISTINCT ?ed) AS ?n) (COUNT(DISTINCT ?edw) AS ?w) WHERE { ?ed wdt:P3450 wd:${id} . OPTIONAL { ?ed wdt:P1346 ?x . BIND(?ed AS ?edw) } }`);
      const n = +cov[0].n.value, w = +cov[0].w.value;
      return n < 12 || w / n < 0.9 ? `winners known for only ${w} of ${n} editions` : null;
    } }) }); }
  /* fun prompts are saved with their full query, so the Studio's "Rebuild answers" works even for ideas it doesn't list */
  for (const [k, f] of Object.entries(FUN)) { const cond = "__CORE__" + f.core + "__POST__" + (f.post || ""); ideas.push({ family: "fun", kind: f.kind, key: "fun:" + k, make: async () => ({
    id: "fun-" + k, ents: [], q: f.q, hint: f.hint, tpl: "fun", params: { tpl: "custom", cond, fun: k },
    cond, min: f.min || 12, minKnown: f.minKnown || 8 }) }); }
  return ideas;
}
export const FUN_KINDS = Object.fromEntries(Object.entries(FUN).map(([k, f]) => ["fun-" + k, f.kind]));
