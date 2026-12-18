// Compare rules-only, model-only and the combined engine on every test set.
//   node ml/evaluate.js          summary
//   node ml/evaluate.js -v       also list every message the combined engine gets wrong
const fs = require("fs");
const path = require("path");
const { analyze } = require(path.join(__dirname, "..", "js", "engine.js"));
const ML = require(path.join(__dirname, "..", "js", "ml-model.js"));
const verbose = process.argv.includes("-v");

const dir = path.join(__dirname, "..", "tests");
const sets = fs.readdirSync(dir).filter((f) => f.endsWith(".json")).sort();
const pct = (a, b) => (b ? ((100 * a) / b).toFixed(1).padStart(5) + "%" : "   - ") + ` (${a}/${b})`;

function score(rows, verdictOf) {
  const s = { scam: 0, scamLow: 0, scamCaught: 0, gen: 0, genFlagged: 0, genScam: 0, exact: 0 };
  rows.forEach((t) => {
    const v = verdictOf(t.text);
    if (v === t.expected) s.exact++;
    if (t.expected !== "low_risk") { s.scam++; if (v === "low_risk") s.scamLow++; else s.scamCaught++; }
    else { s.gen++; if (v !== "low_risk") s.genFlagged++; if (v === "scam") s.genScam++; }
  });
  return s;
}

const modelOnly = (text) => {
  const p = ML.predict(text).probability;
  return p >= 0.9 ? "scam" : p >= 0.7 ? "suspicious" : "low_risk";
};
const all = { rules: [], model: [], combined: [] };
for (const f of sets) {
  const rows = JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
  console.log(`\n${f}  (${rows.length} messages)`);
  console.log("                 scams caught (not low risk)   genuine flagged        exact verdict");
  for (const [name, fn] of [["rules only", (t) => analyze(t, { rulesOnly: true }).verdict], ["model only", modelOnly], ["combined", (t) => analyze(t).verdict]]) {
    const s = score(rows, fn);
    console.log(`  ${name.padEnd(12)}   ${pct(s.scamCaught, s.scam).padEnd(28)} ${pct(s.genFlagged, s.gen).padEnd(22)} ${pct(s.exact, rows.length)}`);
  }
  if (verbose) rows.forEach((t) => {
    const r = analyze(t.text);
    const wrong = (t.expected === "low_risk") !== (r.verdict === "low_risk");
    if (wrong) console.log(`    MISS ${t.id} expected=${t.expected} got=${r.verdict} score=${r.score} ml=${r.ml && r.ml.probability} | ${t.text.slice(0, 90)}`);
  });
}
