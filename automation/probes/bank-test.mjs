/* Test run of the prompt bank builder from a branch (the Prompt bank workflow only runs from main).
   Keeps the log public-safe: counts only; answers go to the private report. */
process.env.PUBLIC_LOG = "1";
process.env.ONLY = process.env.ONLY || "bank-award-golden-boy,bank-club-number,bank-plain-restart";
process.env.REBUILD = "1";
await import("../bankbuild.mjs");
