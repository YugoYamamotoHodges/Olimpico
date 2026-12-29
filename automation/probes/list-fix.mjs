/* Test of the fixed bank builder on prompts already played (their answers are public). Saves nothing. ONLY=id,id to choose. */
process.env.DRY_RUN = "1"; process.env.LLM_BUDGET ||= "1.5";
const { buildOne } = await import("../bankbuild.mjs");
const { BANK } = await import("../bank.mjs");
const { spent } = await import("../ai.mjs");
const PLAYED = ["bank-player-ucl-two-clubs", "bank-player-wc-and-ucl", "bank-player-pl-two-clubs", "bank-stadium-london", "bank-club-red-white-stripes"];
for (const id of PLAYED) {
  const b = BANK.find(x => x.id === id);
  try { const r = await buildOne(b, { onRow: row => console.log("  ANSWERS " + row.answers.map(a => `${a[0]}[${a[1]}]`).join(", ")) }); console.log("  ->", JSON.stringify(r)); } catch (e) { console.log("  ERROR", e.stack); }
  console.log("  spend so far $" + spent().usd.toFixed(3));
}
