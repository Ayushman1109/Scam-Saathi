// Rules-only score and "safe phrase present" flag for every generated training message.
// Used by ml/ablate.py to measure rules + model together. Output: ml/build/rules-scores.jsonl
const fs = require("fs"), path = require("path");
const { analyze, tokenize } = require(path.join(__dirname, "..", "js", "engine.js"));
const RULES = require(path.join(__dirname, "..", "js", "rules.js"));
const safe = RULES.safePhrases.map((p) => " " + tokenize(p).join(" ") + " ");
const out = fs.readFileSync(path.join(__dirname, "data", "generated.jsonl"), "utf8").split("\n").filter(Boolean).map((l) => {
  const t = JSON.parse(l).text, s = " " + tokenize(t).join(" ") + " ";
  return JSON.stringify({ text: t, rules: analyze(t, { rulesOnly: true }).score, safe: safe.some((p) => s.includes(p)) });
});
fs.writeFileSync(path.join(__dirname, "build", "rules-scores.jsonl"), out.join("\n") + "\n");
console.log(`rules scores for ${out.length} generated messages`);
