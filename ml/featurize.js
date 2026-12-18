// Turn message files into feature lists using the exact featurizer the browser uses.
//
//   node ml/featurize.js            -> writes ml/build/train.features.jsonl and ml/build/test-*.features.jsonl
//
// Training inputs:
//   ml/data/generated.jsonl                 (from ml/data/generate.py)
//   ml/data/external/sms_spam_uci.tsv       (public SMS Spam Collection: "ham|spam <TAB> text")
//   ml/data/external/*.csv                  (any extra data you add: columns "text,label", label 1/0 or scam/genuine)
// Test inputs (never used for training): tests/*.json
const fs = require("fs");
const path = require("path");
const { featurize } = require(path.join(__dirname, "..", "js", "ml-model.js"));

const ROOT = path.join(__dirname, "..");
const OUT = path.join(__dirname, "build");
fs.mkdirSync(OUT, { recursive: true });

function parseCsvLine(line) {
  const out = []; let cur = "", q = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (q) { if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c; }
    else if (c === '"') q = true; else if (c === ",") { out.push(cur); cur = ""; } else cur += c;
  }
  out.push(cur); return out;
}
function toLabel(v) {
  v = String(v).trim().toLowerCase();
  if (["1", "scam", "spam", "fraud", "smishing", "phishing"].includes(v)) return 1;
  if (["0", "ham", "genuine", "legit", "benign", "low_risk"].includes(v)) return 0;
  return null;
}

const train = [];
const gen = path.join(__dirname, "data", "generated.jsonl");
fs.readFileSync(gen, "utf8").split("\n").filter(Boolean).forEach((l) => train.push(JSON.parse(l)));

const ext = path.join(__dirname, "data", "external");
if (fs.existsSync(ext)) {
  fs.readdirSync(ext).forEach((f) => {
    const p = path.join(ext, f);
    const lines = fs.readFileSync(p, "utf8").split(/\r?\n/).filter(Boolean);
    let n = 0;
    if (f.endsWith(".tsv")) {
      lines.forEach((l, i) => {
        const tab = l.indexOf("\t"); const y = toLabel(l.slice(0, tab));
        if (y !== null) { train.push({ text: l.slice(tab + 1), label: y, lang: "english", group: `${f}:${i}`, source: f }); n++; }
      });
    } else if (f.endsWith(".csv")) {
      const head = parseCsvLine(lines[0]).map((h) => h.trim().toLowerCase());
      const ti = head.indexOf("text"), li = head.indexOf("label"), gi = head.indexOf("lang"), gr = head.indexOf("group");
      if (ti < 0 || li < 0) { console.warn(`skip ${f}: needs "text" and "label" columns`); return; }
      lines.slice(1).forEach((l, i) => {
        const c = parseCsvLine(l); const y = toLabel(c[li]);
        if (y !== null && c[ti]) { train.push({ text: c[ti], label: y, lang: gi >= 0 ? c[gi] : "unknown", group: gr >= 0 && c[gr] ? c[gr] : `${f}:${i}`, source: f }); n++; }
      });
    }
    console.log(`external ${f}: ${n} messages`);
  });
}

// Drop any training message that also appears in a test set (exact match after normalisation).
const tests = {};
fs.readdirSync(path.join(ROOT, "tests")).filter((f) => f.endsWith(".json")).forEach((f) => {
  tests[f.replace(".json", "")] = JSON.parse(fs.readFileSync(path.join(ROOT, "tests", f), "utf8"));
});
const key = (t) => featurize(t).tokens.join(" ");
const testKeys = new Set(Object.values(tests).flat().map((t) => key(t.text)));
let dropped = 0;
const write = (file, rows) => fs.writeFileSync(path.join(OUT, file), rows.map((r) => JSON.stringify(r)).join("\n") + "\n");

const trainRows = [];
train.forEach((m) => {
  if (testKeys.has(key(m.text))) { dropped++; return; }
  trainRows.push({ text: m.text, f: featurize(m.text).features, y: m.label, lang: m.lang, group: m.group, source: m.source });
});
write("train.features.jsonl", trainRows);
console.log(`train: ${trainRows.length} messages (${dropped} dropped because they appear in a test set)`);

Object.entries(tests).forEach(([name, rows]) => {
  write(`test-${name}.features.jsonl`, rows.map((t) => ({
    id: t.id, f: featurize(t.text).features, y: t.expected === "low_risk" ? 0 : 1, lang: t.lang
  })));
  console.log(`test ${name}: ${rows.length} messages`);
});
