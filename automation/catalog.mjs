/* Every prompt idea the automation can build. Each idea belongs to a family (used to mix each day)
   and, for fun ones, a "kind" (so two birthday prompts or two birthplace prompts never land close together).
   Ideas are only ever used once: a prompt's id is fixed, and ids already in the database are skipped. */
import { has, IS_PLAYER, NOT_WOMEN, POSITIONS, sparql, refdb, norm } from "./engine.mjs";
import { honours, categoryTree, enwikiTitle, category, intersect, titlesCore, canonicalTitles, squadBox, seasonSquad, intlGoalOpponents, playedCollege, categoryTitles } from "./wiki.mjs";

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
const INTL = `?item p:P54/ps:P54 ?ntx . ?ntx wdt:P31 wd:Q135408445 . ${MEN}`;   /* p:/ps: reads old clubs too (wdt: hides them when a current club is marked preferred) */
const fame = n => `?item wikibase:sitelinks ?slx . FILTER(?slx >= ${n})`;
const ukClubWord = w => `?item wdt:P31 wd:Q476028 ; wdt:P17 wd:Q145 ; rdfs:label ?cl . FILTER(LANG(?cl) = "en" && CONTAINS(?cl, "${w}") && !REGEX(?cl, "Women|Ladies|L\\\\.F\\\\.C|W\\\\.F\\\\.C|Reserves|U2[0-9]|U1[0-9]|Academy|Girls"))`;
const anyClubWord = (w, n) => `?item wdt:P31 wd:Q476028 ; rdfs:label ?cl . FILTER(LANG(?cl) = "en" && REGEX(?cl, "${w}") && !REGEX(?cl, "Women|Ladies|Femen|Reserves|U2[0-9]|U1[0-9]|U-?2[0-3]|Academy|Girls| B$| II$"))\n  ${fame(n)}`;
/* p:P115/ps:P115 reads every home-ground statement, so former grounds (White Hart Lane, Highbury) count too */
const groundWord = w => `?tm p:P115/ps:P115 ?item ; wdt:P641 wd:Q2736 . ?item wdt:P17 wd:Q145 ; rdfs:label ?gl . FILTER(LANG(?gl) = "en" && CONTAINS(?gl, "${w}"))`;
const job = q => `${FOOTBALLER}\n  ?item wdt:P106 wd:${q} .`;
const tall = (op, m) => `${FOOTBALLER}\n  ?item p:P2048/psn:P2048/wikibase:quantityAmount ?ht . FILTER(?ht ${op} ${m})`;

const FUN = {
  singer: { kind: "job", q: "Name a footballer who has also released music", hint: "Players Wikidata also lists as singers or musicians.", core: `${FOOTBALLER}\n  VALUES ?mus { wd:Q177220 wd:Q639669 wd:Q2252262 } ?item wdt:P106 ?mus .`, post: MEN },
  father: { kind: "family", q: "Name an international footballer whose father also played professionally", hint: "Men's senior internationals whose dad was a pro too.", core: `${FOOTBALLER}\n  ?item wdt:P22 ?fa . ?fa wdt:P106 wd:Q937857 .`, post: INTL },
  brother: { kind: "family", q: "Name an international footballer whose brother also played professionally", hint: "Men's senior internationals with a brother who was a pro too.", core: `${FOOTBALLER}\n  ?item wdt:P3373 ?sib . ?sib wdt:P106 wd:Q937857 ; wdt:P21 wd:Q6581097 .`, post: INTL },
  tall: { kind: "height", q: "Name an international footballer who is 1.96 m (6 ft 5 in) or taller", hint: "Men's senior internationals. Height as listed on Wikidata.", core: tall(">=", 1.96), post: INTL },
  short: { kind: "height", q: "Name an international footballer who is 1.65 m (5 ft 5 in) or shorter", hint: "Men's senior internationals. Height as listed on Wikidata.", core: tall("<=", 1.65), post: INTL },
  "club-rovers": { kind: "clubword", things: true, q: "Name a British club with “Rovers” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Rovers"), post: "" },
  "club-wanderers": { kind: "clubword", things: true, q: "Name a British club with “Wanderers” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Wanderers"), post: "" },
  "club-athletic": { kind: "clubword", things: true, q: "Name a British club with “Athletic” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Athletic"), post: "" },
  "club-albion": { kind: "clubword", things: true, q: "Name a British club with “Albion” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("Albion"), post: "" },
  "club-county": { kind: "clubword", things: true, q: "Name a British club with “County” in its name", hint: "Men's clubs in the UK, any level, past or present.", core: ukClubWord("County"), post: "" },
  "club-real": { kind: "clubword", things: true, q: "Name a club with “Real” in its name", hint: "Any country. Real Madrid is the easy one.", core: anyClubWord("^Real ", 8), post: "" },
  "club-inter": { kind: "clubword", things: true, q: "Name a club with “Inter” in its name", hint: "Any country. As a word, so Internacional counts too.", core: anyClubWord("(^| )Inter", 8), post: "" },
  "club-sporting": { kind: "clubword", things: true, q: "Name a club with “Sporting” in its name", hint: "Any country, any level.", core: anyClubWord("Sporting", 8), post: "" },
  "club-dynamo": { kind: "clubword", things: true, q: "Name a club with “Dynamo” or “Dinamo” in its name", hint: "Any country. Either spelling counts.", core: anyClubWord("D[iy]namo", 8), post: "" },
  "club-olympique": { kind: "clubword", things: true, q: "Name a club with “Olympique” or “Olympiacos” in its name", hint: "Any country.", core: anyClubWord("Olympi(que|acos|akos)", 6), post: "" },
  "ground-park": { kind: "groundword", things: true, q: "Name a British football ground with “Park” in its name", hint: "Grounds in the UK used by a football club, past or present. Villa Park is a start.", core: groundWord("Park"), post: "" },
  "ground-road": { kind: "groundword", things: true, q: "Name a British football ground with “Road” in its name", hint: "Grounds in the UK used by a football club.", core: groundWord("Road"), post: "" },
  "ground-lane": { kind: "groundword", things: true, q: "Name a British football ground with “Lane” in its name", hint: "Grounds in the UK used by a football club, past or present.", core: groundWord("Lane"), post: "", min: 6, minKnown: 5 },
  "club-old": { kind: "history", things: true, q: "Name a football club founded before 1880", hint: "Any country. Founding year as listed on Wikidata.", core: `?item wdt:P31 wd:Q476028 ; wdt:P571 ?inc . FILTER(YEAR(?inc) < 1880)\n  ${fame(10)}`, post: "" },
  "stadium-70k": { kind: "ground", things: true, q: "Name a football stadium that holds 70,000 or more", hint: "Grounds used by football teams. Capacity as listed on Wikidata.", core: `?tm p:P115/ps:P115 ?item ; wdt:P641 wd:Q2736 . ?item wdt:P1083 ?cap . FILTER(?cap >= 70000)`, post: "" },
};

/* ---------- fun ideas built from English Wikipedia lists (each answer must also be a footballer on Wikidata) ----------
   `titles` fetches the answer list when the idea is built; it's then saved as a plain query, so the Studio's
   "Rebuild answers" works on these too. */
const FOOTBALLER_POST = `${FOOTBALLER}\n  ${MEN}`;
const LEAGUES = { pl: ["the Premier League", "Premier League players"], laliga: ["La Liga", "La Liga players"], seriea: ["Serie A", "Serie A players"],
  bundesliga: ["the Bundesliga", "Bundesliga players"], ligue1: ["Ligue 1", "Ligue 1 players"], mls: ["MLS", "Major League Soccer players"],
  eredivisie: ["the Eredivisie", "Eredivisie players"], primeira: ["Portugal's Primeira Liga", "Primeira Liga players"] };
const LEAGUE_PAIRS = [["pl", "laliga"], ["pl", "seriea"], ["pl", "bundesliga"], ["pl", "ligue1"], ["pl", "mls"], ["pl", "eredivisie"], ["pl", "primeira"],
  ["laliga", "seriea"], ["laliga", "bundesliga"], ["laliga", "ligue1"], ["laliga", "mls"], ["laliga", "primeira"], ["seriea", "bundesliga"], ["seriea", "ligue1"],
  ["seriea", "mls"], ["bundesliga", "ligue1"], ["ligue1", "mls"], ["eredivisie", "laliga"]];
/* surname initial, from Wikipedia's sort key ("Zaha, Wilfried") */
const initial = m => (m.sk || m.title.replace(/\s*\(.*\)$/, "").split(" ").pop()).normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase()[0];
const LETTERS = ["Z", "Y", "V", "J", "K", "I", "O", "W", "U"];
/* EA Sports FC Icons in FC 25, FC 26 or FC 27 (from the in-game lists; every name is checked against Wikipedia and Wikidata) */
const ICONS = ["Pelé", "Diego Maradona", "Zinedine Zidane", "Johan Cruyff", "Franz Beckenbauer", "Bobby Charlton", "Garrincha", "Andrés Iniesta", "Paolo Maldini",
  "Gerd Müller", "Ferenc Puskás", "Lev Yashin", "Roberto Baggio", "Franco Baresi", "Gianluigi Buffon", "Cafu", "Carlos Alberto Torres", "Eusébio", "Thierry Henry",
  "Zlatan Ibrahimović", "Oliver Kahn", "Marco van Basten", "Xavi", "Zico", "Dennis Bergkamp", "George Best", "Iker Casillas", "Alessandro Del Piero", "Toni Kroos",
  "Lothar Matthäus", "Bobby Moore", "Andrea Pirlo", "Raúl (footballer)", "Rivaldo", "Roberto Rivellino", "Roberto Carlos", "Gabriel Batistuta", "Emilio Butragueño",
  "Fabio Cannavaro", "Eric Cantona", "Didier Drogba", "Kenny Dalglish", "Samuel Eto'o", "Luís Figo", "Philipp Lahm", "Hugo Sánchez", "Jairzinho", "Kaká", "Gary Lineker",
  "Marcelo (footballer, born 1988)", "Alessandro Nesta", "Ruud van Nistelrooy", "Carles Puyol", "Alan Shearer", "Sócrates", "Hristo Stoichkov", "Francesco Totti",
  "Javier Zanetti", "Gareth Bale", "David Beckham", "Laurent Blanc", "Petr Čech", "Giorgio Chiellini", "Marcel Desailly", "Rio Ferdinand", "Steven Gerrard",
  "Gheorghe Hagi", "Fernando Hierro", "Geoff Hurst", "Mario Kempes", "Miroslav Klose", "Ronald Koeman", "Michael Laudrup", "Pavel Nedvěd", "Michael Owen",
  "Franck Ribéry", "Juan Román Riquelme", "Wayne Rooney", "Paul Scholes", "Andriy Shevchenko", "Lilian Thuram", "Edwin van der Sar", "Robin van Persie",
  "Patrick Vieira", "John Barnes", "Dunga", "Patrick Kluivert", "Frank Lampard", "Claude Makélélé", "Emmanuel Petit", "Robert Pires", "Frank Rijkaard", "Ian Rush",
  "Davor Šuker", "Fernando Torres", "Nemanja Vidić", "Ian Wright", "Xabi Alonso", "Cha Bum-kun", "Gianfranco Zola", "Ashley Cole", "Sol Campbell", "Hernán Crespo",
  "Michael Essien", "Gennaro Gattuso", "Luis Hernández (footballer, born 1968)", "Roy Keane", "Henrik Larsson", "Juan Sebastián Verón", "Gianluca Zambrotta",
  "Mia Hamm", "Nadine Angerer", "Birgit Prinz", "Alex Morgan", "Homare Sawa", "Camille Abily", "Julie Foudy", "Aya Miyama", "Lotta Schelin", "Caroline Seger",
  "Kelly Smith", "Steffi Jones", "Marinette Pichon", "Sissi (footballer)"];
async function iconTitles() { const m = await canonicalTitles(ICONS); return new Set(m.values()); }
const WC = [["Argentina", 1986], ["West Germany", 1990], ["Brazil", 1994], ["France", 1998], ["Brazil", 2002], ["Italy", 2006], ["Spain", 2010], ["Germany", 2014],
  ["France", 2018], ["Argentina", 2022], ["Spain", 2026]];
const EURO = [["Netherlands", 1988], ["Denmark", 1992], ["Germany", 1996], ["France", 2000], ["Greece", 2004], ["Spain", 2008], ["Spain", 2012], ["Portugal", 2016],
  ["Italy", 2020], ["Spain", 2024]];
const COPA = [["Brazil", 2019], ["Argentina", 2021], ["Argentina", 2024]];
const nice = c => (c === "Netherlands" ? "the Netherlands" : c);
/* famous club teams: every player in the squad section of that season's Wikipedia page who is also listed as having played for the club on Wikidata */
const SEASONS = [
  ["2003–04 Arsenal F.C. season", "Q9617", "Arsenal's 2003–04 “Invincibles”"], ["1998–99 Manchester United F.C. season", "Q18656", "Manchester United's 1998–99 Treble-winning team"],
  ["2008–09 FC Barcelona season", "Q7156", "Barcelona's 2008–09 Treble-winning team"], ["2014–15 FC Barcelona season", "Q7156", "Barcelona's 2014–15 Treble-winning team (the MSN era)"],
  ["2004–05 Liverpool F.C. season", "Q1130849", "Liverpool's 2004–05 Champions League-winning team (Istanbul)"], ["2019–20 Liverpool F.C. season", "Q1130849", "Liverpool's 2019–20 title-winning team"],
  ["2015–16 Leicester City F.C. season", "Q19481", "Leicester City's 2015–16 title-winning team"], ["2004–05 Chelsea F.C. season", "Q9616", "Chelsea's 2004–05 title-winning team (Mourinho's first)"],
  ["2011–12 Chelsea F.C. season", "Q9616", "Chelsea's 2011–12 Champions League-winning team"], ["2017–18 Manchester City F.C. season", "Q50602", "Manchester City's 2017–18 “Centurions”"],
  ["2022–23 Manchester City F.C. season", "Q50602", "Manchester City's 2022–23 Treble-winning team"], ["2012–13 FC Bayern Munich season", "Q15789", "Bayern Munich's 2012–13 Treble-winning team"],
  ["2009–10 Inter Milan season", "Q631", "Inter Milan's 2009–10 Treble-winning team"], ["2016–17 Real Madrid CF season", "Q8682", "Real Madrid's 2016–17 Champions League-winning team"],
  ["2006–07 AC Milan season", "Q1543", "AC Milan's 2006–07 Champions League-winning team"], ["2003–04 FC Porto season", "Q128446", "Porto's 2003–04 Champions League-winning team"],
  ["1994–95 AFC Ajax season", "Q81888", "Ajax's 1994–95 Champions League-winning team"]];
const SCORERS = ["Lionel Messi", "Cristiano Ronaldo", "Harry Kane", "Neymar", "Kylian Mbappé", "Romelu Lukaku", "Robert Lewandowski", "Zlatan Ibrahimović",
  "Thierry Henry", "Wayne Rooney", "Luis Suárez", "Miroslav Klose", "Erling Haaland"];
const NATION_TEAM = "?item wdt:P31/wdt:P279* wd:Q6979593 .";   /* a national association football team */

const WIKI_FUN = {};
for (const [a, b] of LEAGUE_PAIRS) WIKI_FUN[`league-${a}-${b}`] = { kind: "league", q: `Name a player who has played in both ${LEAGUES[a][0]} and ${LEAGUES[b][0]}`,
  hint: "Men's top flights. Any era (the Premier League means 1992 onwards).", titles: () => intersect([LEAGUES[a][1], LEAGUES[b][1]]), post: FOOTBALLER_POST, min: 40, minKnown: 15 };
for (const L of LETTERS) WIKI_FUN[`letter-pl-${L.toLowerCase()}`] = { kind: "letter", q: `Name a Premier League player whose surname starts with ${L}`,
  hint: `Anyone who has played in the Premier League (1992 onwards). Surname as it's usually written: “El Zhar” counts as Z.`,
  titles: async () => new Set((await category("Premier League players")).filter(m => !/^List of /.test(m.title) && initial(m) === L).map(m => m.title)), post: FOOTBALLER_POST, min: 20, minKnown: 10 };
WIKI_FUN["icons"] = { kind: "icon", q: "Name a player who has an Icon card in EA Sports FC", hint: "Icons from FC 25, FC 26 or FC 27 Ultimate Team. Men and women.", titles: iconTitles, post: FOOTBALLER, min: 60, minKnown: 30 };
for (const [k, lg] of [["pl", "pl"], ["laliga", "laliga"], ["seriea", "seriea"]]) WIKI_FUN[`icons-${k}`] = { kind: "icon", q: `Name an EA Sports FC Icon who played in ${LEAGUES[lg][0]}`,
  hint: "Icons from FC 25, FC 26 or FC 27 Ultimate Team.", titles: async () => { const i = await iconTitles(), l = await categoryTitles(LEAGUES[lg][1]); return new Set([...i].filter(t => l.has(t))); }, post: FOOTBALLER, min: 10, minKnown: 8 };
for (const [c, y] of WC) WIKI_FUN[`squad-wc-${c.toLowerCase().replace(/ /g, "")}-${y}`] = { kind: "squad-wc", q: `Name a player from ${nice(c)}'s ${y} World Cup-winning squad`,
  hint: "Anyone in the tournament squad, played or not.", titles: async () => new Set(await squadBox(`${c} squad ${y} FIFA World Cup`)), post: FOOTBALLER, min: 18, minKnown: 8 };
for (const [c, y] of EURO) WIKI_FUN[`squad-euro-${c.toLowerCase()}-${y}`] = { kind: "squad-euro", q: `Name a player from ${nice(c)}'s Euro ${y}-winning squad`,
  hint: "Anyone in the tournament squad, played or not.", titles: async () => new Set(await squadBox(`${c} squad UEFA Euro ${y}`)), post: FOOTBALLER, min: 18, minKnown: 8 };
for (const [c, y] of COPA) WIKI_FUN[`squad-copa-${c.toLowerCase()}-${y}`] = { kind: "squad-euro", q: `Name a player from ${c}'s ${y} Copa América-winning squad`,
  hint: "Anyone in the tournament squad, played or not.", titles: async () => new Set(await squadBox(`${c} squad ${y} Copa América`)), post: FOOTBALLER, min: 18, minKnown: 8 };
for (const [page, club, label] of SEASONS) WIKI_FUN["season-" + page.split(" ")[0].replace("–", "") + "-" + club.toLowerCase()] = { kind: "squad-club", q: `Name a player from ${label}`,
  hint: "Anyone in the squad that season, even for one game.", titles: async () => new Set(await seasonSquad(page)), post: `${FOOTBALLER}\n  ?item p:P54/ps:P54 wd:${club} .`, min: 18, minKnown: 10 };
for (const p of SCORERS) WIKI_FUN["scored-" + p.split(" ").pop().toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "")] = { kind: "scored", things: true,
  q: `Name a country ${p} has scored against`, hint: "His goals for his national team. Former countries count under their old name (West Germany, Serbia and Montenegro).",
  titles: async () => new Set(await intlGoalOpponents(p)), post: NATION_TEAM, min: 15, minKnown: 8, nameFromTitle: true };
WIKI_FUN["college-usmnt"] = { kind: "college", q: "Name a USMNT player who played college soccer in the US", hint: "Men's senior national team players who played for a US college team first.",
  titles: async () => { const c = await playedCollege(), u = await categoryTitles("United States men's international soccer players"); return new Set([...u].filter(t => c.has(t))); }, post: FOOTBALLER, min: 30, minKnown: 10 };
WIKI_FUN["college-pl"] = { kind: "college", q: "Name a Premier League player who played US college soccer", hint: "Anyone who played for a US college team and later in the Premier League.",
  titles: async () => { const c = await playedCollege(), u = await categoryTitles("Premier League players"); return new Set([...u].filter(t => c.has(t))); }, post: FOOTBALLER, min: 12, minKnown: 6 };

/* Wikipedia's player categories for clubs ("Arsenal F.C. players"); two clubs = players in both */
const clubCats = ids => async () => ({ cats: await Promise.all(ids.map(async id => { const t = await enwikiTitle(id); if (!t) throw new Error("no English Wikipedia page for " + id); return t + " players"; })) });

/* ---------- ideas built from the reference database (automation/refdb): cleaned, multi-source club and national-team lists ----------
   Each uses only answer-ready players, and only runs when the data it needs is complete enough (checked at build time). */
const NATIONS = COUNTRIES.map(([id, label]) => ({ id, label }));
const teamRows = key => { const db = refdb(); return (db && db.teams[key]) || []; };   /* [qid, name, sources, apps_wd, goals_wd, apps_tm, start, end, ready] */
const ready = key => teamRows(key).filter(r => r[8]);
/* share of well-confirmed players (2+ sources) that have a value for column i: the data's completeness for this team */
const coverage = (key, i) => { const rs = ready(key).filter(r => r[2].includes(",")); return rs.length ? rs.filter(r => r[i] != null).length / rs.length : 0; };
const qidSet = rows => new Set(rows.map(r => r[0]));
const an = L => ("AEFHILMNORSX".includes(L) ? "an " : "a ") + L;
const aClub = n => (/^[AEIOU]/.test(n) ? "an " : "a ") + n;
const DECADES = [1970, 1980, 1990, 2000, 2010, 2020];
const REF_FUN = {};
for (const [name, id] of CLUBS) for (const L of ["Z", "Q", "X", "J", "K", "V", "W", "Y"]) REF_FUN[`letter-${id.toLowerCase()}-${L.toLowerCase()}`] = { kind: "letter",
  q: `Name ${aClub(name)} player with ${an(L)} in their name`, hint: "Anywhere in the name as it's usually written. Men's first team, any era.",
  qids: async () => qidSet(ready(id).filter(r => norm(r[1]).includes(L.toLowerCase()))), keep: r => norm(r.name).includes(L.toLowerCase()), post: FOOTBALLER_POST, min: 15, minKnown: 8 };
for (const n of NATIONS) for (const d of DECADES) REF_FUN[`debut-${n.id.toLowerCase()}-${d}`] = { kind: "decade",
  q: `Name a player who made his ${n.label.replace(/^the /, "")} debut in the ${d}s`, hint: `First cap for the men's senior team between ${d} and ${d + 9}.`,
  qids: async () => coverage(n.id, 6) < 0.85 ? new Set() : qidSet(ready(n.id).filter(r => r[6] >= d && r[6] < d + 10)), post: FOOTBALLER_POST, min: 15, minKnown: 8 };
for (const [name, id] of CLUBS) for (const d of DECADES) REF_FUN[`joined-${id.toLowerCase()}-${d}`] = { kind: "decade",
  q: `Name a player who first played for ${name} in the ${d}s`, hint: `Their first spell at the club started between ${d} and ${d + 9}.`,
  qids: async () => coverage(id, 6) < 0.85 ? new Set() : qidSet(ready(id).filter(r => r[6] >= d && r[6] < d + 10)), post: FOOTBALLER_POST, min: 20, minKnown: 10 };
const apps = r => Math.max(r[3] || 0, r[5] || 0);
for (const [name, id] of CLUBS) {
  REF_FUN[`apps100-${id.toLowerCase()}`] = { kind: "stats", q: `Name a player with 100 or more appearances for ${name}`, hint: "League appearances as recorded on Wikipedia/Wikidata (Transfermarkt counts from 2012 when higher).",
    qids: async () => coverage(id, 3) < 0.85 ? new Set() : qidSet(ready(id).filter(r => apps(r) >= 100)), post: FOOTBALLER_POST, min: 30, minKnown: 15 };
  REF_FUN[`goals50-${id.toLowerCase()}`] = { kind: "stats", q: `Name a player who scored 50 or more league goals for ${name}`, hint: "League goals as recorded on Wikipedia/Wikidata.",
    qids: async () => coverage(id, 4) < 0.85 ? new Set() : qidSet(ready(id).filter(r => (r[4] || 0) >= 50)), post: FOOTBALLER_POST, min: 12, minKnown: 8 };
}
for (const n of NATIONS) {
  const c = n.label.replace(/^the /, "");
  REF_FUN[`caps50-${n.id.toLowerCase()}`] = { kind: "stats", q: `Name a player with 50 or more caps for ${c}`, hint: "Men's senior internationals.",
    qids: async () => coverage(n.id, 3) < 0.85 ? new Set() : qidSet(ready(n.id).filter(r => (r[3] || 0) >= 50)), post: FOOTBALLER_POST, min: 15, minKnown: 8 };
  REF_FUN[`intlgoals20-${n.id.toLowerCase()}`] = { kind: "stats", q: `Name a player who scored 20 or more goals for ${c}`, hint: "Men's senior internationals.",
    qids: async () => coverage(n.id, 4) < 0.85 ? new Set() : qidSet(ready(n.id).filter(r => (r[4] || 0) >= 20)), post: FOOTBALLER_POST, min: 10, minKnown: 6 };
}
const STARS = ["Lionel Messi", "Cristiano Ronaldo", "Harry Kane", "Erling Haaland", "Kylian Mbappé", "Mohamed Salah", "Robert Lewandowski", "Karim Benzema",
  "Neymar", "Son Heung-min", "Antoine Griezmann", "Luis Suárez", "Sergio Agüero", "Zlatan Ibrahimović", "Romelu Lukaku", "Kevin De Bruyne", "Vinícius Júnior",
  "Bukayo Saka", "Jamie Vardy", "Olivier Giroud"];
const slug = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z]+/g, "-").replace(/^-|-$/g, "");
for (const p of STARS) REF_FUN[`scoredclub-${slug(p)}`] = { kind: "scored-club", things: true, q: `Name a club ${p} has scored against`, clubNames: true,
  hint: "His club goals from the 2012–13 season on, in league, cup and European games.",
  qids: async () => { const db = refdb(); return new Set(((db && db.scored && db.scored[p]) || []).map(r => r[0]).filter(Boolean)); },
  post: "?item wdt:P31/wdt:P279* wd:Q476028 . FILTER NOT EXISTS { ?item wdt:P31/wdt:P279* wd:Q6979593 }", min: 15, minKnown: 8 };   /* clubs only (no national teams) */
/* honours: the trophies and individual awards in a player's Wikipedia "Honours" section (season pages count as their competition) */
/* season pages count as their competition; clubs, people, national teams and generic list pages ("FIFA World Cup awards") are left out */
const NOT_TROPHY = / Final$|awards$|honours|records|statistics|hall of fame|^List of|federation|association$|committee|magazine|\(website\)|season$|^(FIFA|UEFA|CONMEBOL|CONCACAF|CAF|AFC|OFC|FIFPRO|FIFPro|IFFHS|ESPN|Reuters|Forbes|France Football|World Soccer|The Football Association|Professional Footballers' Association|European Sports Media)$/i;
const HONOURS_CORE = titles => `${titlesCore(titles.filter(t => !NOT_TROPHY.test(t))).replace("schema:about ?item .", "schema:about ?x .")}
  OPTIONAL { ?x wdt:P3450 ?comp } BIND(COALESCE(?comp, ?x) AS ?item)`;
/* checked on each item afterwards (inside the first query the optimiser can run these before ?item is bound) */
const HONOURS_POST = `FILTER NOT EXISTS { VALUES ?no { wd:Q476028 wd:Q5 wd:Q6979593 } ?item wdt:P31/wdt:P279* ?no }
  FILTER EXISTS { ?item wdt:P641 wd:Q2736 }   # football only: no honorary degrees or Time 100
  FILTER EXISTS { VALUES ?k { wd:Q13406554 wd:Q618779 wd:Q623109 } ?item wdt:P31/wdt:P279* ?k }`;   /* a competition, league or award ("assist" isn't) */
const HONOUREES = ["Lionel Messi", "Cristiano Ronaldo", "Neymar", "Luka Modrić", "Toni Kroos", "Karim Benzema", "Robert Lewandowski", "Mohamed Salah",
  "Kevin De Bruyne", "Zlatan Ibrahimović", "Andrés Iniesta", "Xavi", "Sergio Ramos", "Thomas Müller", "Manuel Neuer", "Kylian Mbappé", "Gianluigi Buffon",
  "Thierry Henry", "David Beckham", "Wayne Rooney", "Ronaldinho", "Zinedine Zidane", "Paolo Maldini", "Andrea Pirlo", "Philipp Lahm", "Iker Casillas",
  "Ryan Giggs", "Didier Drogba", "Frank Lampard", "Steven Gerrard", "Sergio Busquets", "Dani Alves", "Marcelo (footballer, born 1988)", "Pelé", "Diego Maradona"];
for (const p of HONOUREES) REF_FUN[`honours-${slug(p.replace(/\s*\(.*\)$/, ""))}`] = { kind: "honours", things: true, q: `Name a trophy or individual award ${p.replace(/\s*\(.*\)$/, "")} has won`,
  hint: "Club and international trophies, plus individual awards, as listed in the Honours section of his Wikipedia page.",
  core: async () => { const t = await honours(p); return t.length ? HONOURS_CORE(t) : null; }, post: HONOURS_POST, min: 6, minKnown: 4 };
REF_FUN["awards"] = { kind: "awards", things: true, q: "Name an individual award in men's professional football", hint: "Player, coach and goal awards, worldwide. Team trophies don't count.",
  core: async () => titlesCore((await categoryTree("Association football trophies and awards", 2)).filter(x => !/World Cup Trophy|Conference|College|NCAA|High School|Under-?\d|U-?\d\d|Youth|Women|Ladies|Girls|Hall of Fame|\bAwards$|Féminin|Feminine/i.test(x))),
  post: "?item wdt:P31/wdt:P279* wd:Q618779 . FILTER NOT EXISTS { ?item wdt:P31/wdt:P279* wd:Q13406554 }", min: 30, minKnown: 15 };

/* ---------- the catalog ---------- */
export function allIdeas() {
  const ideas = [];
  for (const [label, id] of CLUBS) { const a = { id, label }; ideas.push({ family: "club", key: "club:" + id, make: async () => ({
    id: "club-" + id.toLowerCase(), ents: [id], q: `Name a player who has played for ${label}`, hint: "Men's first team, any era. Loans count.", tpl: "club_players", params: { tpl: "club_players", a },
    cond: `${has("P54", "wd:" + id, 1)}\n  ${IS_PLAYER}\n  ${NOT_WOMEN}`, apps: ["1"], min: 30, minKnown: 15, cross: clubCats([id]), refdbTeams: [id] }) }); }
  for (const [label, id, m] of CLUBS) { if (!m) continue; const a = { id, label }; ideas.push({ family: "manager", key: "mgr:" + id, make: async () => ({
    id: "mgr-" + id.toLowerCase(), ents: [id], q: `Name someone who has managed ${label}`, hint: "Head coaches only, permanent or caretaker. Any era.", tpl: "managers", params: { tpl: "managers", a },
    cond: `__MANAGERS_${id}__`, min: 10, minKnown: 6 }) }); }
  for (const [n1, n2] of PAIRS) { const a = C[n1], b = C[n2]; if (!a || !b) throw new Error("unknown club in PAIRS: " + (a ? n2 : n1)); ideas.push({ family: "pair", key: `pair:${a.id}|${b.id}`, make: async () => {
    const [x, y] = [a, b].sort((m, n) => m.id.localeCompare(n.id));
    return { id: `both-${x.id}-${y.id}`.toLowerCase(), ents: [a.id, b.id], q: `Name a player who has played for both ${a.label} and ${b.label}`, hint: "Men's first teams, any era. Loans count.", tpl: "two_clubs", params: { tpl: "two_clubs", a, b },
      cond: `${has("P54", "wd:" + a.id, 1)}\n  ${has("P54", "wd:" + b.id, 2)}\n  ${IS_PLAYER}\n  ${NOT_WOMEN}`, apps: ["1", "2"], min: 8, minKnown: 6, cross: clubCats([a.id, b.id]), refdbTeams: [a.id, b.id] };
  } }); }
  for (const [cid, label] of COUNTRIES) for (const pos of Object.keys(POSITIONS)) ideas.push({ family: "nation", key: `nat:${cid}:${pos}`, make: async () => ({
    id: `natpos-${cid}-${pos}`.toLowerCase(), ents: [cid], q: `Name a ${POSITIONS[pos]} who has played for ${label}`, hint: "Men's senior national team. Youth caps don't count.", tpl: "nation_position", params: { tpl: "nation_position", a: { id: cid, label }, pos },
    cond: `__SENIOR_NT_${cid}_1__\n  ${IS_PLAYER}\n  ${NOT_WOMEN}\n  __POS_${pos}__`, apps: ["1"], min: 20, minKnown: 8,
    refdbTeams: [cid], refdbAdd: false,   /* positions come from Wikidata, so only drop flagged answers */
    cross: async () => ({ cats: [cid === "Q30" ? "United States men's international soccer players" : `${label.replace(/^the /, "")} men's international footballers`], extras: false }) }) });
  for (const [id, phrase] of AWARDS) ideas.push({ family: "award", key: "award:" + id, make: async () => ({
    id: "award-" + id.toLowerCase(), ents: [id], q: `Name a winner of ${phrase}`, hint: "Any year.", tpl: "award", params: { tpl: "award", a: { id, label: phrase } },
    cond: has("P166", "wd:" + id, 1), min: 15, minKnown: 6 }) }); /* Wikidata misses winners on small award lists, so need 15+ */
  for (const [id, phrase] of TROPHIES) { const cond = `?ed wdt:P3450 wd:${id} ; wdt:P1346 ?item . ?item wdt:P31/wdt:P279* wd:Q476028 .`; ideas.push({ family: "trophy", key: "trophy:" + id, make: async () => ({
    id: "won-" + id.toLowerCase(), ents: [id], q: `Name a club that has won ${phrase}`, hint: "Every edition. Clubs, past or present.", tpl: "custom", params: { tpl: "custom", cond },
    cond, min: 8, minKnown: 5, people: false,
    /* only use a trophy if Wikidata knows the winner of nearly every edition, so no real winner is missing */
    precheck: async () => {
      const cov = await sparql(`SELECT (COUNT(DISTINCT ?ed) AS ?n) (COUNT(DISTINCT ?edw) AS ?w) WHERE { ?ed wdt:P3450 wd:${id} . OPTIONAL { ?ed wdt:P1346 ?x . BIND(?ed AS ?edw) } }`);
      const n = +cov[0].n.value, w = +cov[0].w.value;
      return n < 12 || w / n < 0.9 ? `winners known for only ${w} of ${n} editions` : null;
    } }) }); }
  /* fun prompts are saved with their full query, so the Studio's "Rebuild answers" works even for ideas it doesn't list */
  for (const [k, f] of Object.entries(FUN)) { const cond = "__CORE__" + f.core + "__POST__" + (f.post || ""); ideas.push({ family: "fun", kind: f.kind, key: "fun:" + k, make: async () => ({
    id: "fun-" + k, ents: [], q: f.q, hint: f.hint, tpl: "fun", params: { tpl: "custom", cond, fun: k },
    cond, min: f.min || 12, minKnown: f.minKnown || 8, people: !f.things }) }); }
  /* Wikipedia-list ideas: the list is fetched at build time, then stored as a normal query */
  for (const [k, f] of Object.entries(WIKI_FUN)) ideas.push({ family: "fun", kind: f.kind, key: "fun:" + k, make: async () => ({
    id: "fun-" + k, ents: [], q: f.q, hint: f.hint, tpl: "fun", params: { tpl: "custom", fun: k }, people: !f.things,
    min: f.min || 12, minKnown: f.minKnown || 8, nameFromTitle: !!f.nameFromTitle,
    prepare: async spec => {
      const titles = await f.titles();
      if (titles.size < (f.min || 12)) return `Wikipedia list has only ${titles.size} names`;
      spec.cond = spec.params.cond = "__CORE__" + titlesCore(titles) + "__POST__" + (f.post || "");
      spec.source = titles.size;
      return null;
    } }) });
  for (const [k, f] of Object.entries(REF_FUN)) ideas.push({ family: "fun", kind: f.kind, key: "fun:" + k, make: async () => ({
    id: "fun-" + k, ents: [], q: f.q, hint: f.hint, tpl: "fun", params: { tpl: "custom", fun: k }, people: !f.things,
    min: f.min || 12, minKnown: f.minKnown || 8, keep: f.keep, clubNames: !!f.clubNames,
    prepare: async spec => {
      let core;
      if (f.qids) { const q = await f.qids(); if (q.size < (f.min || 12)) return `reference database has only ${q.size} (or its data for this team is too patchy)`; core = "VALUES ?item { " + [...q].map(x => "wd:" + x).join(" ") + " }"; spec.source = q.size; }
      else { core = await f.core(); if (!core) return "no source list"; }
      spec.cond = spec.params.cond = "__CORE__" + core + "__POST__" + (f.post || "");
      return null;
    } }) });
  return ideas;
}
export const FUN_KINDS = Object.fromEntries([...Object.entries(FUN), ...Object.entries(WIKI_FUN), ...Object.entries(REF_FUN)].map(([k, f]) => ["fun-" + k, f.kind]));
