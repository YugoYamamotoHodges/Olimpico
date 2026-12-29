/* Public-safe test of record-based prompts not played yet: counts only, no names. Saves nothing. */
process.env.DRY_RUN = "1";
const real = console.log.bind(console); console.log = () => {};
const { buildOne } = await import("../bankbuild.mjs");
const { BANK } = await import("../bank.mjs");
for (const id of ["bank-player-usmnt-pl", "bank-player-college", "bank-player-surname-colour"]) {
  let n = null; const t = Date.now();
  try { const r = await buildOne(BANK.find(x => x.id === id), { onRow: row => { n = [1, 2, 3, 4, 5].map(k => row.answers.filter(a => a[1] === k).length).join("/"); } }); real(id, JSON.stringify(r), "tiers", n, Math.round((Date.now() - t) / 1000) + "s"); } catch (e) { real(id, "ERROR", e.message.slice(0, 200)); }
}
