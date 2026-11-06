import fs from 'fs';
const UA = { 'User-Agent': 'OlimpicoProbe/1.0 (https://playolimpico.com)' };
const out = {}; const W = 'https://en.wikipedia.org/w/api.php?format=json&formatversion=2&';
const j = async (u, o = {}) => { const r = await fetch(u, { headers: { ...UA, ...(o.headers || {}) } }); if (!r.ok) return { _status: r.status, _body: (await r.text()).slice(0, 300) }; return r.json(); };
async function catMembers(cat, ns = 0) {
  const t = []; let c = '';
  do { const r = await j(`${W}action=query&list=categorymembers&cmtitle=${encodeURIComponent('Category:' + cat)}&cmnamespace=${ns}&cmlimit=500${c}`);
    if (!r.query) return { err: r }; t.push(...r.query.categorymembers.map(x => x.title)); c = r.continue ? '&cmcontinue=' + encodeURIComponent(r.continue.cmcontinue) : ''; } while (c);
  return t;
}
const log = (k, v) => { out[k] = v; console.log(k, typeof v === 'object' ? JSON.stringify(v).slice(0, 600) : v); };
// --- Supabase: plays + past prompts (no device ids or names kept)
const SB = 'https://qoizyuoqcjldpcxpkzdg.supabase.co/rest/v1/', KEY = 'sb_publishable__Yh21HJ3CDo9IZVygg0kaw_QS4UplPH';
const sbh = { apikey: KEY, Authorization: 'Bearer ' + KEY };
let plays = [], from = 0;
while (true) { const r = await fetch(`${SB}plays?select=day,prompt_id,canon,tier,points&order=id&limit=1000&offset=${from}`, { headers: sbh }); const d = await r.json(); if (!Array.isArray(d)) { log('plays_err', d); break; } plays.push(...d); if (d.length < 1000) break; from += 1000; }
if (!plays.length || plays[0].canon === undefined) { const r = await fetch(`${SB}plays?select=day,prompt_id,canon,tier,points&limit=100000`, { headers: sbh }); plays = await r.json(); }
log('plays_n', Array.isArray(plays) ? plays.length : plays);
const pr = await fetch(`${SB}prompts?select=id,q,day,template,params,answers,meta&status=eq.approved&order=day`, { headers: sbh }); const prompts = await pr.json();
log('prompts_n', Array.isArray(prompts) ? prompts.length + ' with meta: ' + prompts.filter(p => p.meta && p.meta.rows).length : prompts);
fs.writeFileSync('probes/out/plays.json', JSON.stringify(plays)); fs.writeFileSync('probes/out/prompts.json', JSON.stringify(prompts));
// --- league categories
const leagues = ['Premier League players', 'La Liga players', 'Serie A players', 'Bundesliga players', 'Ligue 1 players', 'Major League Soccer players', 'Eredivisie players', 'Primeira Liga players', 'English Football League players', 'Scottish Premiership players', 'Saudi Pro League players'];
const L = {};
for (const l of leagues) { const m = await catMembers(l); L[l] = Array.isArray(m) ? new Set(m) : new Set(); log('cat ' + l, Array.isArray(m) ? m.length : m); }
const inter = (a, b) => [...L[a]].filter(x => L[b].has(x));
for (const [a, b] of [['Premier League players', 'La Liga players'], ['Premier League players', 'Serie A players'], ['La Liga players', 'Serie A players'], ['Premier League players', 'Bundesliga players'], ['Serie A players', 'Ligue 1 players'], ['Premier League players', 'Major League Soccer players'], ['La Liga players', 'Major League Soccer players'], ['Bundesliga players', 'La Liga players']]) { const x = inter(a, b); log(`∩ ${a} / ${b}`, x.length + ' e.g. ' + x.slice(0, 12).join(', ')); }
fs.writeFileSync('probes/out/leagues.json', JSON.stringify(Object.fromEntries(Object.entries(L).map(([k, v]) => [k, [...v]]))));
// --- club / national-team categories
for (const c of ['Arsenal F.C. players', 'FC Barcelona players', 'Real Madrid CF players', 'England men\'s international footballers', 'England international footballers', 'United States men\'s international soccer players', 'Germany men\'s international footballers', 'Germany international footballers']) { const m = await catMembers(c); log('cat ' + c, Array.isArray(m) ? m.length : m); }
// --- squad templates
for (const p of ['Germany squad 2014 FIFA World Cup', 'Spain squad 2010 FIFA World Cup', 'Arsenal F.C. squad', 'Arsenal', 'Manchester United F.C. 1998–99', 'Brazil squad 2002', 'France squad 1998', 'Argentina squad 2022']) { const r = await j(`${W}action=query&list=prefixsearch&pssearch=${encodeURIComponent(p)}&psnamespace=10&pslimit=15`); log('tpl ' + p, r.query ? r.query.prefixsearch.map(x => x.title) : r); }
const lt = await j(`${W}action=query&prop=links&titles=${encodeURIComponent('Template:Germany squad 2014 FIFA World Cup')}&plnamespace=0&pllimit=100`); log('links germany 2014', lt.query ? lt.query.pages[0].links?.map(x => x.title) : lt);
const inv = await j(`${W}action=parse&page=${encodeURIComponent('The Invincibles (football)')}&prop=sections|links&format=json`); log('invincibles sections', inv.parse ? inv.parse.sections.map(s => s.line) : inv);
// --- scored against
for (const n of ['Lionel Messi', 'Cristiano Ronaldo', 'Robert Lewandowski', 'Thierry Henry', 'Alan Shearer', 'Wayne Rooney', 'Harry Kane', 'Zlatan Ibrahimović', 'Erling Haaland', 'Mohamed Salah', 'Sergio Agüero', 'Karim Benzema', 'Luis Suárez', 'Kylian Mbappé', 'Neymar']) {
  const r = await j(`${W}action=query&list=search&srsearch=${encodeURIComponent('intitle:"goals scored by ' + n + '"')}&srlimit=5&srnamespace=0`); log('goals ' + n, r.query ? r.query.search.map(x => x.title) : r); }
// --- college
for (const c of ['College men\'s soccer players in the United States', 'Men\'s college soccer players in the United States', 'NCAA Division I men\'s soccer players', 'College soccer players in the United States']) { const m = await catMembers(c, 14); log('subcats ' + c, Array.isArray(m) ? m.length + ' ' + m.slice(0, 8).join(' | ') : m); }
// --- EA ratings (icons)
for (const u of ['https://drop-api.ea.com/rating/ea-sports-fc?locale=en&limit=100&offset=0&gender=0&rarityIds=12', 'https://www.ea.com/games/ea-sports-fc/ratings?rarity=12']) { try { const r = await fetch(u, { headers: UA }); const t = await r.text(); log('ea ' + u, r.status + ' ' + t.slice(0, 500)); } catch (e) { log('ea ' + u, String(e)); } }
for (const u of ['https://www.futbin.com/26/players?version=icons', 'https://fifauteam.com/fc-26-icons/', 'https://www.fifplay.com/ea-fc-26-icons/']) { try { const r = await fetch(u, { headers: UA }); const t = await r.text(); log('web ' + u, r.status + ' len ' + t.length); fs.writeFileSync('probes/out/' + u.split('/')[2] + '.html', t); } catch (e) { log('web ' + u, String(e)); } }
fs.writeFileSync('probes/out/r1.json', JSON.stringify(out, null, 1));
