/* runs the reference database build (Python) on GitHub's machines; ONLY=Q.. limits teams */
import { execSync } from "node:child_process";
const only = process.env.ONLY ?? "Q9617,Q7156,Q30,Q81888,Q19593";
execSync("python3 -m pip install --quiet duckdb", { stdio: "inherit" });
execSync(`python3 refdb/test_clean.py && python3 refdb/build.py --out probes/out ${only ? "--only " + only : ""}`, { stdio: "inherit" });
