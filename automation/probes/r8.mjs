/* runs the reference database build (Python) on GitHub's machines; ONLY=Q.. limits teams */
import { execSync } from "node:child_process";
const only = process.env.ONLY ?? "Q8701,Q15789,Q131499,Q75729";
execSync("python3 -m pip install --quiet duckdb", { stdio: "inherit" });
execSync(`python3 refdb/test_clean.py && python3 refdb/build.py --out probes/out ${only ? "--only " + only : ""}`, { stdio: "inherit" });
