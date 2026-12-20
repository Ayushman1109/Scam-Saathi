# On-device classifier

Scam Saathi now has two layers:

1. **Rules** (`js/rules.js`, `js/engine.js`): curated phrases, safe-phrase masking, link/APK/phone checks. They are precise and give quotable evidence, but miss any wording that isn't in the lists.
2. **Classifier** (`js/ml-model.js` + `js/ml-weights.js`): a logistic regression over character 3–5-grams and word 1–2-grams. It scores wording the rules have never seen ("new number, send money", "customs clearance fee", "stuck at the airport").

Both run in the browser. Nothing is sent anywhere. The model is about 500 KB (about 136 KB gzipped), loads with the page, works offline via the service worker, and takes under a millisecond per message.

## How the two are combined

The classifier's probability becomes points on the same scale as the rules:

| Model probability | Points added |
| --- | --- |
| below 0.6 | 0 |
| 0.6 → 0.9 | 0 → 5 (linear) |
| 0.9 and above | 5 (a "strong" hit: scam on its own) |

If one of the curated safe phrases in `rules.js` fires (official advisories, delivery OTP wording, "credited to your account"), the model's points are halved. The verdict thresholds (≥5 scam, ≥2.5 suspicious) are unchanged.

When the model contributes 1.5 points or more, the result card shows an extra warning sign: *"Wording closely matches known scam messages (on-device model: N% scam-like)"*, with the message's words that pushed the score up most. That keeps the explanation evidence-based.

The fusion settings (0.6 / 0.9 / halve) were chosen with `ml/tune-fusion.js` on **out-of-fold** predictions over the training data, not on the test sets.

## Results

Grouped 5-fold cross-validation holds out whole templates, so every message is scored by a model that never saw that phrasing.

| On held-out Indian-context templates (3,320 generated messages) | Scams flagged | Genuine flagged |
| --- | --- | --- |
| Rules only | 82.5% | 5.8% |
| Rules + model | 97.4% | about 11% |

On Hinglish scam-call lines whose sentences never appear in training (India Cyber Scam Hinglish Dataset, three sentence-disjoint splits), rules + model catch 94.7% of scams with no genuine calls flagged. Before that dataset was added they caught 70.6%: police blackmail and digital-arrest openers were the biggest gap.

On the public SMS Spam Collection (UK spam, out-of-fold), the rules catch 17% of spam and rules + model catch about 86%, with under 1% of genuine messages flagged.

Test sets in `tests/` (never used for training or for choosing settings). "Caught" means the verdict was not low risk.

| Test set | Rules only: caught · genuine flagged | Rules + model: caught · genuine flagged |
| --- | --- | --- |
| `testset.json` (30, written before this work) | 20/20 · 0/10 | 20/20 · 0/10 |
| `unseen-testset.json` (68, written before this work) | 44/44 · 0/24 | 44/44 · 1/24 (TRAI advisory, yellow) |
| `fresh-testset.json` (93, new) | 36/52 · 2/41 | 50/52 · 2/41 (both from the rules) |
| `adult-bait-testset.json` (22, new) | 14/14 · 0/8 | 14/14 · 0/8 |
| `advance-fee-testset.json` (22, new) | 13/13 · 0/9 | 13/13 · 0/9 |
| `gift-bait-testset.json` (19, new) | 10/10 · 0/9 | 10/10 · 0/9 |

Read these numbers with care:

- **The rules were tuned on `testset.json` and `unseen-testset.json`**, which is why rules alone score 100% there. Those sets say little about new messages.
- **`fresh-testset.json` was written in the same session as the training templates**, so it is optimistic for the model. Treat it as a regression set for known gaps, not a blind benchmark.
- **The honest number to quote is the grouped CV above, and better still a blind set** that someone outside the team collects (real forwarded messages, anonymised) and that nobody looks at until the final evaluation.
- `node tests/run-tests.js --all` reports 94/98 exact verdicts. Every scam is still flagged and no genuine message is red; the four differences are red vs yellow (the u50 advisory is yellow, three scams moved between yellow and red).

## Retraining

```bash
pip install -r ml/requirements.txt     # numpy, scipy, scikit-learn
python3 ml/data/generate.py            # 1. generated Indian-context messages -> ml/data/generated.jsonl
python3 ml/data/translations.py        #    hand translations -> ml/data/external/translated_hi_bn_hl.csv
python3 ml/data/prepare_external.py --hinglish-json data.json --scams-csv internet_scams_archive.csv   # only if re-importing
node ml/featurize.js                   # 2. features, computed by js/ml-model.js itself
python3 ml/train.py                    # 3. grouped CV, train, export js/ml-weights.js
node ml/rules-scores.js && (cd ml && python3 ablate.py)   # optional: compare data mixes
node ml/tune-fusion.js                 # optional: re-check the fusion settings
node ml/evaluate.js -v                 # rules vs model vs combined on every tests/*.json
```

`featurize.js` uses the same featurizer the browser uses, so training and inference can't drift apart (verified: Python and browser probabilities agree to 1e-15). Training is deterministic.

## Training data (31,971 messages)

The datasets are kept out of git; only the trained weights are published. `ml/data/external/README.md` lists where each file comes from and how to rebuild it.

| Source | Rows used | Notes |
| --- | --- | --- |
| `generated.jsonl` (from `ml/data/generate.py`) | 3,837 | English, Hinglish, Hindi, Bengali; 19 scam types (incl. adult-content bait and "pay a little, get a lot back") plus hard genuine cases and look-alikes |
| `sms_spam_uci.tsv` | 5,574 | Public SMS Spam Collection (Almeida & Hidalgo, UCI); mostly UK, casual English chat |
| `hinglish_scam_dataset.csv` | 87 | From a Hinglish/English scam dataset (Hugging Face). Of its 3,787 rows, 3,700 were copies of the SMS Spam Collection and were dropped |
| `internet_scams_archive_en_hi.csv` | 21,574 | "Internet Scams Archive" (Kaggle, fully synthetic, CC-BY-4.0 "proposed"). English and Hindi rows only. All links and phone numbers removed, because every link used a placeholder domain and genuine rows never had one (it would have taught "any link = scam"). Weighted at half the share of the other sources |
| `hinglish_calls.csv` | 743 | "India Cyber Scam Hinglish Dataset" (Kaggle): phone-call style Hinglish lines. 10,000 rows but only 743 distinct, so de-duplicated; greetings appear in both classes and are ignored when grouping for CV. Mostly police blackmail / digital arrest, KYC, parcel, lottery |
| `translated_hi_bn_hl.csv` | 165 | 55 English messages (27 scam, 28 genuine) from the sources above, hand-translated by Claude into Hindi, Bengali and Hinglish with light localisation (rupees, Indian names), keeping OTP/KYC/UPI/account in English |

**How the sources are balanced:** every (language, label) cell gets the same total weight. Inside a cell, every source gets the same share, except the synthetic archive, which gets half. This stops 15,000 synthetic English scams from drowning out the Indian-context data.

**What the extra data did** (`ml/ablate.py`, grouped CV on held-out Indian templates, rules + model):

| Training mix | Scams flagged | Genuine flagged |
| --- | --- | --- |
| Generated + SMS collection only | 96.0% | 8.3% |
| + Hinglish dataset + translations | 95.1% | 9.4% |
| + scams archive at half weight | 96.7% | 9.9% |
| + Hinglish calls dataset (shipped) | 96.7% | 10.2% |

These differences are small, within noise, because this metric only covers our own templates. The real gain shows on messages unlike them: the Hinglish calls dataset raised scams caught on held-out call lines from 70.6% to 94.7% (above), and on `fresh-testset.json` the model alone went from 44/52 to 48/52 scams caught and from 1/41 to 0/41 genuine flagged. The archive scores 99.6–100% on its own held-out templates, a sign that it is very repetitive. It adds scam types (romance, tech support, fake stores, investment groups) more than it adds variety of wording.

**Translation as augmentation:** translating both classes keeps language from becoming a label cue, and each translation shares its original's CV group, so cross-validation can't be inflated by a translated copy. Formal machine-translated Hindi doesn't look like real scam SMS, so keep the English loanwords, and don't translate the test sets. More translated data from real messages is the cheapest next improvement for Hindi and Bengali.

**Add your own data:** drop any CSV with `text,label` columns (label `1/0` or `scam/genuine`; optional `lang` and `group`) into `ml/data/external/` and rerun steps 2–3. Check each dataset's licence before redistributing it in the repo.

Any training message identical to a test message is dropped automatically.

## Known limits

- Almost all training data is synthetic (our templates plus the archive). Real-world phrasing will score lower than the CV suggests until real messages are added.
- It is binary (scam vs genuine). When only the model fires, the card falls back to the generic "Suspicious Links or Urgency" category and advice. A next step would be a per-category model (same pipeline, one-vs-rest) so the advice matches the scam type.
- Pure story-style messages with no scam vocabulary ("Hello dear, I am stuck at the airport…") still slip through.
