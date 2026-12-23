/* The repo is public, and so are its Actions logs. Upcoming prompts and their answers must never appear there,
   or anyone could look up tomorrow's Olímpico.

   With PUBLIC_LOG=1 (set in the workflows), everything the automation prints goes into a private report instead,
   which saveReport() uploads to the Supabase Storage bucket "reports" (private: only the secret key reads it).
   Only what is passed to pub() reaches the public log: counts and status, never prompts or answers.

   Import this module first, so that it is in place before anything else prints. */
import { format } from "node:util";

export const PUBLIC = /^(1|true|yes)$/i.test(process.env.PUBLIC_LOG || "");
const lines = [];
const real = console.log.bind(console);

if (PUBLIC) {
  const keep = (...a) => { lines.push(format(...a)); };
  console.log = keep; console.info = keep; console.warn = keep; console.debug = keep;
  /* errors stay private too: a Supabase or Claude error can quote a prompt */
  console.error = (...a) => { lines.push("ERROR " + format(...a)); };
}

/* a line that is safe for everyone to read */
export function pub(...a) { const s = format(...a); lines.push(s); real(s); }

export function fullLog() { return lines.join("\n"); }

/* Upload the full report to the private "reports" bucket. Returns its path, or null. Never throws. */
export async function saveReport(sb, name) {
  try {
    const { error: be } = await sb.storage.createBucket("reports", { public: false });
    if (be && !/exist/i.test(be.message)) throw be;
    const path = `${new Date().toISOString().slice(0, 16).replace(":", "")}-${name}.md`;
    const { error } = await sb.storage.from("reports").upload(path, new Blob([fullLog()], { type: "text/markdown" }), { upsert: true, contentType: "text/markdown" });
    if (error) throw error;
    return path;
  } catch (e) { real("Couldn't save the private report: " + (e.message || e)); return null; }
}
