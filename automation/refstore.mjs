/* The reference database lives in the private Supabase Storage bucket "refdb", not in the (public) repo:
   it holds every answer the autopilot can build prompts from.

     node refstore.mjs upload <dir>     uploads answers.json, refdb.sqlite and report.md from <dir>  (refdb workflow)
     node refstore.mjs download <file>  saves answers.json to <file>, if a build exists              (autopilot)
     node refstore.mjs report <file> <name>  uploads <file> to the private "reports" bucket as <name>  (probes)

   Env: SUPABASE_SECRET_KEY. */
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { createClient } from "@supabase/supabase-js";

const KEY = process.env.SUPABASE_SECRET_KEY;
if (!KEY) { console.log("SUPABASE_SECRET_KEY isn't set: no reference database."); process.exit(0); }
const sb = createClient(process.env.SUPABASE_URL || "https://qoizyuoqcjldpcxpkzdg.supabase.co", KEY, { auth: { persistSession: false } });
const bucket = () => sb.storage.from("refdb");
const [cmd, arg] = process.argv.slice(2);

if (cmd === "upload") {
  const { error: be } = await sb.storage.createBucket("refdb", { public: false });
  if (be && !/exist/i.test(be.message)) throw be;
  for (const [name, type] of [["answers.json", "application/json"], ["refdb.sqlite", "application/vnd.sqlite3"], ["report.md", "text/markdown"]]) {
    const file = join(arg, name);
    if (!existsSync(file)) { console.log(`missing ${name}, not uploaded`); continue; }
    const { error } = await bucket().upload(name, new Blob([readFileSync(file)], { type }), { upsert: true, contentType: type });
    if (error) throw new Error(`upload of ${name} failed: ${error.message}`);
    console.log(`uploaded ${name}`);
  }
} else if (cmd === "download") {
  const { data, error } = await bucket().download("answers.json");
  if (error || !data) { console.log("no reference database yet"); process.exit(0); }
  writeFileSync(arg, Buffer.from(await data.arrayBuffer()));
  console.log("reference database fetched");
} else if (cmd === "report") {
  const { error: be } = await sb.storage.createBucket("reports", { public: false });
  if (be && !/exist/i.test(be.message)) throw be;
  const name = process.argv[4];
  const { error } = await sb.storage.from("reports").upload(name, new Blob([readFileSync(arg)], { type: "text/plain" }), { upsert: true, contentType: "text/plain" });
  if (error) throw new Error(`upload failed: ${error.message}`);
  console.log(`output saved privately: Supabase → Storage → reports → ${name}`);
} else {
  console.log("usage: node refstore.mjs upload <dir> | download <file> | report <file> <name>"); process.exit(1);
}
