import fs from 'fs';
import { allIdeas } from '../catalog.mjs';
import { buildRows, difficulty, toDbRow, pickOlimpico, crossCheck, suggestions, tierRows, RARITY } from '../engine.mjs';
const want = (process.env.ONLY || 'fun:league-pl-laliga,fun:league-seriea-mls,fun:league-pl-eredivisie,fun:letter-pl-z,fun:letter-pl-q,fun:letter-pl-u,fun:icons,fun:icons-pl,fun:icons-seriea,fun:squad-wc-germany-2014,fun:squad-wc-westgermany-1990,fun:squad-wc-spain-2026,fun:squad-euro-greece-2004,fun:squad-euro-spain-2008,fun:squad-copa-argentina-2021,fun:season-200304-q9617,fun:season-199899-q18656,fun:season-201516-q19481,fun:season-200809-q7156,fun:season-201718-q50602,fun:season-200405-q1130849,fun:scored-messi,fun:scored-ronaldo,fun:scored-kane,fun:scored-pulisic,fun:college-usmnt,fun:college-pl,club:Q9617,club:Q204357,pair:Q18656|Q5794,nat:Q30:Q193592,nat:Q142:Q336286').split(',');
const ideas = allIdeas().filter(i => want.includes(i.key));
console.log('ideas', ideas.length, 'missing', want.filter(k => !ideas.some(i => i.key === k)));
const out = [];
for (const idea of ideas) {
  const t0 = Date.now();
  try {
    const s = await idea.make();
    if (s.prepare) { const why = await s.prepare(s); if (why) { console.log(`✗ ${s.id}: ${why}`); out.push({ id: s.id, q: s.q, fail: why }); continue; } }
    const rows = await buildRows(s.cond, s.apps || []);
    let cr = null; if (s.cross) { const x = await s.cross(); cr = await crossCheck(rows, x.cats, { extras: x.extras !== false }); }
    const d = difficulty(rows);
    const row = toDbRow({ id: s.id, q: s.q, hint: s.hint, template: s.tpl, params: s.params, rows, people: s.people !== false });
    const star = pickOlimpico(row);
    const tiers = [1, 2, 3, 4, 5].map(k => row.answers.filter(a => a[1] === k).length);
    const ok = rows.length >= s.min && d.known >= s.minKnown;
    console.log(`${ok ? '✓' : '✗'} ${s.id} "${s.q}" · ${rows.length} answers (list ${s.source ?? '-'}) · known ${d.known} · tiers ${tiers.join('/')} · Olímpico ${star} · ${((Date.now() - t0) / 1000).toFixed(0)}s${cr ? ' · cross ' + JSON.stringify(cr) : ''}`);
    console.log('    tap-in: ' + row.answers.filter(a => a[1] === 1).slice(0, 12).map(a => a[0]).join(', '));
    console.log('    scorpion: ' + row.answers.filter(a => a[1] === 4).sort(() => .5 - Math.random()).slice(0, 8).map(a => a[0]).join(', '));
    if (cr && cr.checked) console.log('    wikidata only: ' + rows.filter(r => r.c === 'wd').slice(0, 10).map(r => r.name).join(', ') + ' | added: ' + rows.filter(r => r.c === 'wp').slice(0, 10).map(r => r.name).join(', '));
    out.push({ id: s.id, q: s.q, ok, n: rows.length, known: d.known, answers: row.answers, c: rows.map(r => [r.name, r.c, r.pv, r.sl]) });
  } catch (e) { console.log(`✗ ${idea.key}: ERROR ${e.stack}`); }
}
fs.writeFileSync('probes/out/r4.json', JSON.stringify(out));
