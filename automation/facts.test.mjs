import { test } from "node:test";
import assert from "node:assert/strict";
import { honourClubs, meetsHonours, usefulRedirect } from "./facts.mjs";
import { quotesHold } from "./ai.mjs";
import { proofText, confirmStar, STAR_CHECK, offDay } from "./star.mjs";
import { addRedirects } from "./bankbuild.mjs";
import { honourNames } from "./wiki.mjs";

const UCL = ["UEFA Champions League"], PL = ["Premier League"];
const ALONSO = `Intro.\n==Honours==\n===Player===\n'''Liverpool'''<ref name="S">{{cite web | url = https://x.com/a/ | title = X}}</ref>
* [[FA Cup]]: [[2005–06 FA Cup|2005–06]]
* [[UEFA Champions League]]: [[2004–05 UEFA Champions League|2004–05]]; runner-up: [[2006–07 UEFA Champions League|2006–07]]

'''Real Madrid'''
* UEFA Champions League: [[2013–14 UEFA Champions League|2013–14]]

'''Individual'''
* [[UEFA Champions League]] Squad of the Season: 2013–14

===Manager===
'''Bayer Leverkusen'''
* [[UEFA Champions League]]: 2023–24
==References==
'''Elsewhere'''
* [[UEFA Champions League]]: 2001–02`;
const ZIYECH = `==Honours==\n'''Chelsea'''\n*[[UEFA Champions League]]: [[2020–21 UEFA Champions League|2020–21]]\n\n'''Individual'''\n*[[UEFA Champions League]] Breakthrough XI: 2019`;

test("clubs are read from the Honours section: winners only, as a player, by club", () => {
  assert.deepEqual([...honourClubs(ALONSO, UCL, 1992)], [["Liverpool", [2004]], ["Real Madrid", [2013]]]);
  assert.deepEqual([...honourClubs(ZIYECH, UCL, 1992).keys()], ["Chelsea"]);
  assert.equal(honourClubs("no such section", UCL), null);
});
test("one club isn't two, a runner-up season isn't a win, and the year limit counts", () => {
  const two = [{ comp: UCL, from: 1992, clubs: 2 }];
  assert.equal(meetsHonours(ALONSO, two), true);
  assert.equal(meetsHonours(ZIYECH, two), false);
  assert.equal(meetsHonours(`==Honours==\n'''Milan'''\n* [[UEFA Champions League]] runner-up: 2004–05\n'''Ajax'''\n* [[UEFA Champions League]]: 1994–95`, two), false);
  assert.equal(meetsHonours(`==Honours==\n'''A'''\n* [[UEFA Champions League]]: 1989–90\n'''B'''\n* [[UEFA Champions League]]: 1994–95`, two), false);
  assert.equal(meetsHonours("nothing to read", two), null);
});
test("the season can be part of the link", () => {
  const w = `==Honours==\n'''Arsenal'''\n*[[Premier League]]: [[2003–04 FA Premier League|2003–04]]\n'''Manchester City'''\n*[[2011–12 Premier League|Premier League: 2011–12]]\n'''Celtic'''\n*[[Scottish Premiership]]: 2016–17`;
  assert.deepEqual([...honourClubs(w, PL, 1992)], [["Arsenal", [2003]], ["Manchester City", [2011]]]);
});
test("another country's Premier League isn't the Premier League", () => {
  const w = `==Honours==\n'''Hapoel'''\n* [[Israeli Premier League|Premier League]]: 2009–10\n'''Maccabi'''\n* [[Israeli Premier League|Premier League]]: 2012–13`;
  assert.equal(meetsHonours(w, [{ comp: PL, from: 1992, clubs: 2 }]), false);
});
test("proof quotes must really be in the article", () => {
  const text = "He won the Champions League with Porto in 2004 and Barcelona in 2006.";
  assert.equal(quotesHold(["Champions League with Porto in 2004", "Barcelona in 2006"], text), true);
  assert.equal(quotesHold(["won it with Chelsea in 2012"], text), false);
  assert.equal(quotesHold([], text), false);
});
test("the proof text keeps the honours and the lines about the prompt", () => {
  const t = proofText("Intro. ".repeat(300) + "\nHe wore a red shirt with stripes for years at the club.\nUnrelated line about something else entirely here.\n== Honours ==\nCup: 2001", "Name a club that plays in red-and-white stripes");
  assert.match(t, /stripes for years/); assert.match(t, /Cup: 2001/); assert.doesNotMatch(t, /Unrelated line/);
});
test("other names are accepted, but never one that belongs to another answer", () => {
  const rows = [{ name: "Emirates Stadium", al: ["Arsenal Stadium"], article: "https://en.wikipedia.org/wiki/Emirates_Stadium" }, { name: "Boleyn Ground", al: [], article: "https://en.wikipedia.org/wiki/Boleyn_Ground" }];
  addRedirects(rows, new Map([["Boleyn Ground", ["Upton Park Stadium", "The Boleyn", "Arsenal Stadium", "History of the Boleyn Ground", "Boleyn Ground (1904)"]]]));
  assert.deepEqual(rows[1].al, ["Upton Park Stadium", "The Boleyn"]);
  assert.equal(usefulRedirect("Highbury"), true);
});
test("an Olímpico from the old check is checked again; one Yugo reviewed stands", async () => {
  const row = { q: "x", hint: "", answers: [["A B", 5]], meta: { rows: [], starCheck: { name: "A B", v: STAR_CHECK } } };
  assert.equal(await confirmStar(row), "A B");
  const reviewed = { ...row, meta: { rows: [], starCheck: { name: "A B" }, auto: { family: "bank", reviewed: true, bank: { approved: true } } } };
  assert.equal(await confirmStar(reviewed), "A B");
  const old = { q: "x", hint: "", answers: [["A B", 5]], meta: { rows: [{ n: "A B", c: null, pv: 1, sl: 1, s: true }], starCheck: { name: "A B" }, auto: { family: "bank", bank: { approved: true } } } };
  delete process.env.ANTHROPIC_API_KEY;
  assert.equal(await confirmStar(old), "A B", "Claude is off: unchanged until it can be checked");
  assert.equal(await confirmStar({ ...old, meta: { ...old.meta, starCheck: null } }), null, "never checked: not certain");
});

test("a trophy won once and lost another year still counts as won", () => {
  const got = honourNames(`* [[FA Cup]]: [[2015–16 FA Cup|2015–16]]; runner-up: 2004–05
* [[Football League Cup|League Cup]] runner-up: 2002–03
* [[Copa América]]: runner-up 2015
* [[Premier League]]: 2006–07
* [[PFA Young Player of the Year]]<ref>x runner-up</ref>
Not a bullet: 2001`);
  assert.deepEqual(got, ["FA Cup", "Premier League", "PFA Young Player of the Year"]);
});

test("an event prompt planned for another day is off its day", () => {
  const row = (on, day) => ({ meta: { plan: day && { day }, auto: { bank: { on } } } });
  assert.equal(offDay(row("2027-06-20", "2027-01-01")), true);
  assert.equal(offDay(row("2027-06-20", "2027-06-20")), false);
  assert.equal(offDay(row(null, "2027-01-01")), false);
  assert.equal(offDay(row("2027-06-20", null)), false);
});
