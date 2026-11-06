import fs from 'fs';
import { allIdeas } from '../catalog.mjs';
import { buildRows, difficulty, toDbRow, pickOlimpico, crossCheck, suggestions, tierRows, RARITY, titleNames } from '../engine.mjs';
const want = (process.env.ONLY || 'fun:season-201920-q1130849,fun:season-201718-q50602,fun:season-202223-q50602,fun:season-201617-q8682,fun:father,fun:tall').split(',');
const ideas = allIdeas().filter(i => want.includes(i.key));
console.log('ideas', ideas.length, 'missing', want.filter(k => !ideas.some(i => i.key === k)));
const out = [];
for (const idea of ideas) {
  const t0 = Date.now();
  try {
    const s = await idea.make();
    if (s.prepare) { const why = await s.prepare(s); if (why) { console.log(`✗ ${s.id}: ${why}`); out.push({ id: s.id, q: s.q, fail: why }); continue; } }
    const rows = await buildRows(s.cond, s.apps || []); if (s.nameFromTitle) titleNames(rows);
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
