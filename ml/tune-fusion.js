// Choose how much weight the classifier gets inside the engine, WITHOUT touching the test sets.
// Uses out-of-fold probabilities from ml/train.py (each message scored by a model that never saw
// its template), runs the rules on the same messages, and tries combinations.
//   node ml/tune-fusion.js
const fs = require("fs");
const path = require("path");
const { analyze } = require(path.join(__dirname, "..", "js", "engine.js"));

// generated Indian-context messages + the public SMS collection (the large synthetic archive is skipped: the rules are slow on 20k long messages)
const rows = fs.readFileSync(path.join(__dirname, "build", "oof.jsonl"), "utf8").split("\n").filter(Boolean).map(JSON.parse)
  .filter((r) => r.source === "generated" || r.source === "sms_spam_uci.tsv");
rows.forEach((r) => { r.rules = analyze(r.text, { rulesOnly: true }).score; });

function evalCombo(floor, full, subset) {
  let scam = 0, caught = 0, gen = 0, flagged = 0;
  subset.forEach((r) => {
    const pts = Math.max(0, Math.min(1, (r.p - floor) / (full - floor))) * 5;
    const flaggedNow = r.rules + pts >= 2.5;
    if (r.y === 1) { scam++; if (flaggedNow) caught++; } else { gen++; if (flaggedNow) flagged++; }
  });
  return { recall: caught / scam, fpr: flagged / gen };
}
const gen = rows.filter((r) => r.source === "generated");
const uci = rows.filter((r) => r.source === "sms_spam_uci.tsv");
const base = evalCombo(2, 3, gen), baseU = evalCombo(2, 3, uci);
console.log(`rules only           generated: caught ${(100 * base.recall).toFixed(1)}%  genuine flagged ${(100 * base.fpr).toFixed(1)}%   | public SMS: caught ${(100 * baseU.recall).toFixed(1)}%  flagged ${(100 * baseU.fpr).toFixed(1)}%`);
for (const floor of [0.4, 0.5, 0.6, 0.7]) for (const full of [0.85, 0.9, 0.95, 0.99]) {
  if (full <= floor + 0.1) continue;
  const a = evalCombo(floor, full, gen), b = evalCombo(floor, full, uci);
  console.log(`floor ${floor} full ${full}   generated: caught ${(100 * a.recall).toFixed(1)}%  genuine flagged ${(100 * a.fpr).toFixed(1)}%   | public SMS: caught ${(100 * b.recall).toFixed(1)}%  flagged ${(100 * b.fpr).toFixed(1)}%`);
}
