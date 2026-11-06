const UA = { 'User-Agent': 'OlimpicoProbe/1.0 (https://playolimpico.com; epicyugo@gmail.com)' };
const W = 'https://en.wikipedia.org/w/api.php?format=json&formatversion=2&maxlag=5&';
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function j(u) { for (let a = 0; a < 6; a++) { await sleep(400); const r = await fetch(u, { headers: UA }); if (r.status === 429 || r.status === 503) { await sleep(5000 * (a + 1)); continue; } if (!r.ok) return { _status: r.status }; return r.json(); } return { _status: 'gave up' }; }
async function cat(c, ns = 0) { const t = []; let k = ''; do { const r = await j(`${W}action=query&list=categorymembers&cmtitle=${encodeURIComponent('Category:' + c)}&cmnamespace=${ns}&cmlimit=500${k}`); if (!r.query) return r; t.push(...r.query.categorymembers.map(x => x.title)); k = r.continue ? '&cmcontinue=' + encodeURIComponent(r.continue.cmcontinue) : ''; } while (k); return t; }
const wt = async t => { const r = await j(`${W}action=query&prop=revisions&rvprop=content&rvslots=main&redirects=1&titles=${encodeURIComponent(t)}`); const p = r.query && r.query.pages[0]; return p && p.revisions ? p.revisions[0].slots.main.content : null; };
const log = (k, v) => console.log('##', k, '\n', typeof v === 'string' ? v : JSON.stringify(v).slice(0, 1800));
for (const c of ['FIFA World Cup winning squad navigational boxes', 'UEFA European Championship winning squad navigational boxes', 'UEFA Euro winning squad navigational boxes', 'Copa América winning squad navigational boxes']) { const m = await cat(c, 10); log('nav ' + c, Array.isArray(m) ? m.length + ': ' + m.join(' | ') : m); }
for (const t of ['2003–04 Arsenal F.C. season', '1998–99 Manchester United F.C. season', '2015–16 Leicester City F.C. season', '2008–09 FC Barcelona season', '2004–05 Liverpool F.C. season']) {
  const w = await wt(t); if (!w) { log(t, 'MISSING'); continue; }
  const m = [...w.matchAll(/\{\{\s*(Fs player|Football squad player|Fs2 player|nat fs g player|Fs start|football squad2 player)[^}]*\}\}/gi)].map(x => x[0]);
  const i = w.search(/==\s*(Squad|First[- ]team squad|Players|Squad statistics)/i);
  log(t, 'templates ' + m.length + ' e.g. ' + m.slice(0, 3).join(' ') + '\n --- section at ' + i + ': ' + (i >= 0 ? w.slice(i, i + 1200) : ''));
}
const ex = await j(`${W}action=expandtemplates&prop=wikitext&text=${encodeURIComponent('{{fb|CRO}}\n{{fb|SCG}}\n{{fb|USA}}\n{{fb|KOR}}')}`); log('expand', ex);
const sub = await cat("College men's soccer players in Indiana", 14); log('indiana subcats', sub);
const t0 = Date.now(); const states = await cat("College men's soccer players in the United States", 14); let teams = [];
for (const s of states.filter(x => /players in /.test(x))) { const m = await cat(s.replace(/^Category:/, ''), 14); if (Array.isArray(m)) teams.push(...m); }
log('college team cats', teams.length + ' in ' + ((Date.now() - t0) / 1000) + 's: ' + teams.slice(0, 20).join(' | '));
const q = `SELECT ?item ?title WHERE { VALUES ?title { "Manuel Neuer"@en "Mats Hummels"@en "Philipp Lahm"@en } ?a schema:name ?title ; schema:isPartOf <https://en.wikipedia.org/> ; schema:about ?item . }`;
const r = await fetch('https://query.wikidata.org/sparql', { method: 'POST', headers: { ...UA, Accept: 'application/sparql-results+json', 'Content-Type': 'application/x-www-form-urlencoded' }, body: 'query=' + encodeURIComponent(q) }); log('wdqs titles', await r.text());
