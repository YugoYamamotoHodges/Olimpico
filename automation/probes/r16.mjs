/* checks the three Claude steps on small inputs */
import { recall, review, ideas, spent } from "../ai.mjs";
const rows = ["Thierry Henry", "Bukayo Saka", "Martin Ødegaard", "Emile Smith Rowe", "Lukas Podolski", "Mikel Arteta", "Carl Jenkinson", "Krystian Bielik", "Mesut Özil", "Gabriel Jesus",
  "Ainsley Maitland-Niles", "Calum Chambers", "Declan Rice", "Héctor Bellerín", "Sead Kolašinac", "Takuma Asano", "Robin van Persie", "Aaron Ramsey", "Nicolás Pépé", "Joel Campbell"].map(name => ({ name }));
const r = await recall("Name a player who has played for Arsenal since 2010", rows);
console.log("recall:", JSON.stringify(r), rows.map(x => `${x.name} ${x.l}`).join(" | "));
const fam = ["Daley Blind", "Eden Hazard", "Romelu Lukaku", "Federico Chiesa", "Thiago Alcântara", "Kasper Schmeichel", "Paul Pogba", "Jordi Cruyff", "Giovanni Simeone"].map((name, i) => ({ name, qid: "Q" + i, c: "wd" }));
const rv = await review("Name an international footballer born in 1990 or later whose father also played professionally", "Men's senior internationals whose dad was a pro too.", fam);
console.log("review:", JSON.stringify({ wrong: rv && rv.wrong.map(x => x.name), missing: rv && rv.missing }));
const id = await ideas([{ key: "club:Q9617", q: "Name a player who has played for Arsenal" }, { key: "fun:letter-q9617-z", q: "Name an Arsenal player with a Z in their name" }, { key: "fun:awards", q: "Name an individual award in men's professional football" }], ["Name a club that has won the FA Cup"], ["Arsenal", "Barcelona", "Chelsea", "Real Madrid"]);
console.log("ideas:", JSON.stringify(id));
console.log("spent:", JSON.stringify(spent()));
