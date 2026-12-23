/* After the "mul" label fix: does the row query return Messi and Agüero again? */
import { buildRows } from "../engine.mjs";
const rows = await buildRows(`__CORE__VALUES ?item { wd:Q615 wd:Q119562 wd:Q266613 }__POST__`, [], { views: false });
console.log("rows", rows.map(r => `${r.qid} ${r.name} al=${r.al.length}`).join(" | "));
