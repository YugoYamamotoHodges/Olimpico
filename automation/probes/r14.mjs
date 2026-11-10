/* checks the Anthropic key works, then a dry calibration */
import { execSync } from "node:child_process";
const key = process.env.ANTHROPIC_API_KEY || "";
console.log("key present:", !!key, key ? "length " + key.length + ", starts " + key.slice(0, 7) : "");
for (const model of ["claude-haiku-5-5", "claude-sonnet-5-5"]) {
  const r = await fetch("https://api.anthropic.com/v1/messages", { method: "POST", headers: { "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json" },
    body: JSON.stringify({ model, max_tokens: 20, messages: [{ role: "user", content: "Reply with the word ok." }] }) });
  const j = await r.json(); console.log(model, r.status, JSON.stringify(j).slice(0, 300));
}
execSync("DRY_RUN=1 node calibrate.mjs", { stdio: "inherit" });
