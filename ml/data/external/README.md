# External training data (not committed)

The trained weights in `js/ml-weights.js` are published. The datasets they were trained on are kept local.
To retrain, put these files here (exact names), then run the steps in `ml/README.md`.

| File here | Where it comes from | How it is made |
| --- | --- | --- |
| `sms_spam_uci.tsv` | SMS Spam Collection (UCI ML Repository; also on Kaggle) | `label<TAB>text`, as distributed |
| `hinglish_scam_dataset.csv` | Hinglish & English scam text dataset (Hugging Face, `data.json`) | `python3 ml/data/prepare_external.py --hinglish-json data.json` |
| `internet_scams_archive_en_hi.csv` | Internet Scams Archive (Kaggle, `internet_scams_archive.csv`) | `python3 ml/data/prepare_external.py --scams-csv internet_scams_archive.csv` |
| `hinglish_calls.csv` | India Cyber Scam Hinglish Dataset (Kaggle) | `python3 ml/data/prepare_external.py --hinglish-calls India_Cyber_Scam_Hinglish_Dataset.csv` |
| `translated_hi_bn_hl.csv` | Hand translations in `ml/data/translations.py` | `python3 ml/data/translations.py` |

Any other CSV with `text,label` columns (optional `lang`, `group`) dropped here is picked up automatically.
