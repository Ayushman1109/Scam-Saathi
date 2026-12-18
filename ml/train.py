"""Train the on-device scam classifier and export it to js/ml-weights.js.

    python3 ml/data/generate.py   # 1. build the generated training messages
    node ml/featurize.js          # 2. compute features with the browser's own featurizer
    python3 ml/train.py           # 3. train, cross-validate, export

Model: L2-regularised logistic regression. Each message is a binary bag of features
(word unigrams, word bigrams, character 3-5 grams), scaled by 1/sqrt(number of known features)
so that long and short messages are comparable. The browser computes exactly this.

Cross-validation is grouped by template: every generated message that came from the same
pretext/template stays in the same fold, so the CV score measures how the model does on
phrasing it has not seen, not on near-copies of training sentences.
"""
import json
import os
from collections import Counter, defaultdict

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
OUT_JS = os.path.join(HERE, "..", "js", "ml-weights.js")

MIN_DF = 2            # a feature must appear in at least 2 training messages
MAX_FEATURES = 25000  # keep the strongest weights after training (controls file size)
C = 2.0               # inverse regularisation strength (picked with the grouped CV below)


def load(name):
    with open(os.path.join(BUILD, name), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def matrix(rows, vocab):
    data, ind, ptr = [], [], [0]
    for r in rows:
        idx = sorted({vocab[f] for f in r["f"] if f in vocab})
        v = 1.0 / np.sqrt(len(idx)) if idx else 0.0
        ind.extend(idx)
        data.extend([v] * len(idx))
        ptr.append(len(ind))
    return csr_matrix((data, ind, ptr), shape=(len(rows), len(vocab)), dtype=np.float64)


def build_vocab(rows, min_df=MIN_DF):
    df = Counter(f for r in rows for f in set(r["f"]))
    feats = sorted(f for f, c in df.items() if c >= min_df)
    return {f: i for i, f in enumerate(feats)}


# Relative weight of each data source inside a (language, label) cell. Default 1.0 = every source
# in a cell gets the same total weight, so 15,000 synthetic English scams from one archive cannot
# drown out the Indian-context data. Set a source to 0 to leave it out. Chosen with ml/ablate.py.
SOURCE_SHARE = {"internet_scams_archive_en_hi.csv": 0.5}
EXCLUDE = set(filter(None, os.environ.get("ML_EXCLUDE", "").split(",")))


def sample_weights(rows):
    # every (language, label) cell gets the same total weight, so 4,800 English chats
    # cannot drown out 200 Bengali genuine messages; inside a cell, sources are balanced too
    cell = Counter((r["lang"], r["y"]) for r in rows)
    src = Counter((r["lang"], r["y"], r["source"]) for r in rows)
    nsrc = Counter((l, y) for (l, y, s) in src)
    w = np.array([SOURCE_SHARE.get(r["source"], 1.0) / (src[(r["lang"], r["y"], r["source"])] * nsrc[(r["lang"], r["y"])])
                  for r in rows])
    # re-normalise so every cell still sums to the same total
    tot = defaultdict(float)
    for r, wi in zip(rows, w):
        tot[(r["lang"], r["y"])] += wi
    w = np.array([wi / tot[(r["lang"], r["y"])] for r, wi in zip(rows, w)])
    return w * len(rows) / w.sum()


def fit(rows, vocab, c=C):
    X = matrix(rows, vocab)
    y = np.array([r["y"] for r in rows])
    m = LogisticRegression(C=c, max_iter=3000, solver="liblinear", random_state=0)
    m.fit(X, y, sample_weight=sample_weights(rows))
    return m


def metrics(y, p, thr=0.5):
    y, p = np.asarray(y), np.asarray(p)
    pred = p >= thr
    tp = int((pred & (y == 1)).sum()); fn = int((~pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum()); tn = int((~pred & (y == 0)).sum())
    return {"recall": tp / max(1, tp + fn), "false_alarm": fp / max(1, fp + tn), "acc": (tp + tn) / max(1, len(y)),
            "tp": tp, "fn": fn, "fp": fp, "tn": tn}


def grouped_cv(rows, c, k=5):
    groups = [r["group"] for r in rows]
    oof = np.zeros(len(rows))
    for tr, te in GroupKFold(n_splits=k).split(rows, groups=groups):
        tr_rows = [rows[i] for i in tr]
        vocab = build_vocab(tr_rows)
        m = fit(tr_rows, vocab, c)
        oof[te] = m.predict_proba(matrix([rows[i] for i in te], vocab))[:, 1]
    return oof


def report(title, rows, p, thr=0.5):
    y = [r["y"] for r in rows]
    m = metrics(y, p, thr)
    print(f"{title:34s} scams caught {m['recall']:6.1%}  genuine flagged {m['false_alarm']:6.1%}  acc {m['acc']:6.1%}  (n={len(rows)})")
    by = defaultdict(list)
    for r, pi in zip(rows, p):
        by[r["lang"]].append((r["y"], pi))
    for lang in sorted(by):
        yy, pp = zip(*by[lang])
        ml = metrics(yy, pp, thr)
        print(f"    {lang:10s} scams caught {ml['recall']:6.1%} ({ml['tp']}/{ml['tp'] + ml['fn']})   genuine flagged {ml['false_alarm']:6.1%} ({ml['fp']}/{ml['fp'] + ml['tn']})")


def main():
    rows = [r for r in load("train.features.jsonl") if r["source"] not in EXCLUDE and SOURCE_SHARE.get(r["source"], 1.0) > 0]
    print(f"training messages: {len(rows)}  ({Counter(r['y'] for r in rows)[1]} scam)\n")

    import sys
    if "--tune" in sys.argv:
        for c in [0.5, 1, 2, 4, 8]:
            oof = grouped_cv(rows, c)
            gen = [i for i, r in enumerate(rows) if r["source"] == "generated"]
            print(f"C={c}")
            report("  grouped CV (generated only)", [rows[i] for i in gen], oof[gen])

    print("Grouped 5-fold CV (whole templates held out):")
    oof = grouped_cv(rows, C)
    gen = [i for i, r in enumerate(rows) if r["source"] == "generated"]
    ext = [i for i, r in enumerate(rows) if r["source"] != "generated"]
    report("  generated Indian-context msgs", [rows[i] for i in gen], oof[gen])
    with open(os.path.join(BUILD, "oof.jsonl"), "w", encoding="utf-8") as f:  # used by ml/tune-fusion.js
        for r, p in zip(rows, oof):
            f.write(json.dumps({"text": r["text"], "y": r["y"], "lang": r["lang"], "source": r["source"], "p": round(float(p), 4)}, ensure_ascii=False) + "\n")
    if ext:
        report("  public SMS / external data", [rows[i] for i in ext], oof[ext])

    # final model: train on everything, keep the strongest MAX_FEATURES weights, refit on those
    vocab = build_vocab(rows)
    m = fit(rows, vocab)
    coef = m.coef_[0]
    keep = np.argsort(-np.abs(coef))[:MAX_FEATURES]
    inv = {i: f for f, i in vocab.items()}
    vocab2 = {inv[i]: j for j, i in enumerate(sorted(keep))}
    m2 = fit(rows, vocab2)
    coef2 = m2.coef_[0]
    weights = {f: round(float(coef2[i]), 3) for f, i in vocab2.items() if abs(coef2[i]) >= 0.0005}
    # refit once more on exactly the exported set so browser == python
    vocab3 = {f: i for i, f in enumerate(sorted(weights))}
    m3 = fit(rows, vocab3)
    weights = {f: round(float(m3.coef_[0][i]), 4) for f, i in vocab3.items()}
    bias = round(float(m3.intercept_[0]), 4)
    print(f"\nexported features: {len(weights)}")

    # held-out test sets (never seen in training)
    print("\nHeld-out test sets (model alone, threshold 0.5):")
    for f in sorted(os.listdir(BUILD)):
        if f.startswith("test-"):
            t = load(f)
            p = m3.predict_proba(matrix(t, vocab3))[:, 1]
            report("  " + f.replace("test-", "").replace(".features.jsonl", ""), t, p)

    meta = {
        "version": 1,
        "type": "logistic-regression/char3-5+word1-2",
        "trainedOn": len(rows),
        "bias": bias,
        "weights": weights,
    }
    js = ("/* Generated by ml/train.py — do not edit by hand. Retrain with: python3 ml/train.py */\n"
          "(function (root) {\n  var M = " + json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + ";\n"
          "  if (typeof module !== \"undefined\" && module.exports) module.exports = M; else root.SCAM_ML_WEIGHTS = M;\n"
          "})(typeof globalThis !== \"undefined\" ? globalThis : this);\n")
    with open(OUT_JS, "w", encoding="utf-8") as f:
        f.write(js)
    print(f"\nwrote {OUT_JS} ({os.path.getsize(OUT_JS) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
