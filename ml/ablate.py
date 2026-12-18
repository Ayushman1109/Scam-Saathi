"""Compare training-data mixes with grouped cross-validation (whole templates held out).

    node ml/rules-scores.js && python3 ml/ablate.py

Main metric: rules + model on held-out generated Indian-context messages (the same fusion the
engine uses). Also reports the model alone on each external source that is included.
The test sets in tests/ are NOT used here.
"""
import json
import os
import numpy as np
import train as T

BUILD = T.BUILD
ALL = T.load("train.features.jsonl")
RS = {}
with open(os.path.join(BUILD, "rules-scores.jsonl"), encoding="utf-8") as f:
    for l in f:
        d = json.loads(l)
        RS[d["text"]] = d

ISA, JS, TR = "internet_scams_archive_en_hi.csv", "hinglish_scam_dataset.csv", "translated_hi_bn_hl.csv"
CALLS = "hinglish_calls.csv"
CONFIGS = [
    ("A  previous data only", {ISA: 0, JS: 0, TR: 0, CALLS: 0}),
    ("E  + Hinglish/archive/translations", {ISA: 0.5, CALLS: 0}),
    ("G  E + Hinglish calls, share 0.5", {ISA: 0.5, CALLS: 0.5}),
    ("H  E + Hinglish calls, share 1.0", {ISA: 0.5, CALLS: 1.0}),
]


def fused(rows, p):
    sc = c = g = fl = 0
    for r, pi in zip(rows, p):
        rs = RS[r["text"]]
        pts = max(0.0, min(1.0, (pi - 0.6) / 0.3)) * 5
        if rs["safe"]:
            pts /= 2
        hit = rs["rules"] + pts >= 2.5
        if r["y"]:
            sc += 1; c += hit
        else:
            g += 1; fl += hit
    return c / sc, fl / g


def alone(rows, p, thr=0.5):
    y = np.array([r["y"] for r in rows]); pr = np.array(p) >= thr
    rec = (pr & (y == 1)).sum() / max(1, (y == 1).sum())
    fpr = (pr & (y == 0)).sum() / max(1, (y == 0).sum())
    return rec, fpr


for name, share in CONFIGS:
    T.SOURCE_SHARE = share
    rows = [r for r in ALL if share.get(r["source"], 1.0) > 0]
    oof = T.grouped_cv(rows, T.C)
    gen = [i for i, r in enumerate(rows) if r["source"] == "generated"]
    rec, fpr = fused([rows[i] for i in gen], oof[gen])
    line = f"{name:38s} rules+model on Indian generated: scams {rec:6.1%}  genuine flagged {fpr:5.1%}"
    by_lang = {}
    for lang in ("english", "hinglish", "hindi", "bengali"):
        idx = [i for i in gen if rows[i]["lang"] == lang]
        by_lang[lang] = fused([rows[i] for i in idx], oof[idx])
    line += "   | " + "  ".join(f"{l[:3]} {a:4.0%}/{b:3.0%}" for l, (a, b) in by_lang.items())
    print(line)
    for src in ("sms_spam_uci.tsv", JS, TR, CALLS):
        idx = [i for i, r in enumerate(rows) if r["source"] == src]
        if idx:
            a, b = alone([rows[i] for i in idx], oof[idx])
            print(f"      model alone on {src:34s} scams {a:6.1%}  genuine flagged {b:5.1%}  (n={len(idx)})")
