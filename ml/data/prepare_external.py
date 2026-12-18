"""Convert downloaded datasets into ml/data/external/*.csv (columns: text,label,lang,group).

    python3 ml/data/prepare_external.py --hinglish-json path/to/data.json --scams-csv path/to/internet_scams_archive.csv

--hinglish-json  {"rows": [{"text", "label"}]}. Most rows are copies of the UCI SMS Spam Collection,
                 which is already in ml/data/external/sms_spam_uci.tsv; only the rows not found there
                 are kept, so nothing is counted twice.
--scams-csv      "Internet Scams Archive" (fully synthetic, template generated). Kept: English and Hindi.
                 Every link in it uses a placeholder domain (.example/.invalid/.test), and genuine rows
                 never contain a link or phone number. Left in, that teaches "any link = scam", so links
                 and phone numbers are removed from ALL rows and the data only teaches wording.
                                  Rows from the same generation template share a CV group.
--hinglish-calls "India Cyber Scam Hinglish Dataset" (Kaggle): phone-call style Hinglish lines, 10,000 rows
                 but only ~740 distinct. De-duplicated; greetings ("Namaste sir", "Ji haan suniye", ...)
                 appear in both classes so they carry no label, and they are ignored when grouping, so
                 variants of the same core sentence share a CV group.
"""
import argparse
import csv
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.join(HERE, "external")
HINGLISH_HINTS = re.compile(r"\b(hai|hain|kar|karo|karein|aap|aapka|aapke|mujhe|bhai|nahi|kya|ke liye|se|ko|mein|me|chahiye|bhejo|paisa|rupaye)\b", re.I)
URL = re.compile(r"(?:https?://|www\.)\S+|\b\S+\.(?:example|invalid|test)\b\S*", re.I)
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def clean(t):
    t = URL.sub("", t)
    t = PHONE.sub("", t)
    t = re.sub(r"\s+([,.:;!?])", r"\1", t)
    t = re.sub(r"(?:\bhere|\bat|\bon|\bto)\s*[:,.]?\s*(?=[.,]|$)", "", t, flags=re.I)
    return re.sub(r"\s{2,}", " ", t).strip(" :,")


def write(name, rows):
    path = os.path.join(EXT, name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["text", "label", "lang", "group"])
        w.writerows(rows)
    print(f"wrote {len(rows)} rows -> {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hinglish-json")
    ap.add_argument("--scams-csv")
    ap.add_argument("--hinglish-calls")
    a = ap.parse_args()
    os.makedirs(EXT, exist_ok=True)

    if a.hinglish_json:
        uci = set()
        with open(os.path.join(EXT, "sms_spam_uci.tsv"), encoding="utf-8") as f:
            for line in f:
                uci.add(line.split("\t", 1)[1].strip())
        rows = json.load(open(a.hinglish_json, encoding="utf-8"))["rows"]
        out = []
        for i, r in enumerate(rows):
            t = r["text"].strip()
            if t in uci:
                continue
            lang = "hinglish" if len(HINGLISH_HINTS.findall(t)) >= 2 else "english"
            out.append([t, int(r["label"]), lang, f"hinglish_json:{i}"])
        print(f"hinglish json: {len(rows)} rows, {len(rows) - len(out)} already in the UCI collection")
        write("hinglish_scam_dataset.csv", out)

    if a.scams_csv:
        out = []
        with open(a.scams_csv, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["language"] not in ("English", "Hindi"):
                    continue
                t = clean(r["message_text"])
                if len(t) < 15:
                    continue
                out.append([t, 1 if r["label"] == "Scam" else 0, r["language"].lower(), "isa:" + r["generation_template_id"]])
        write("internet_scams_archive_en_hi.csv", out)

    if a.hinglish_calls:
        greet = re.compile(r"^(?:hello (?:ji|sir|ma'am)|ji haan suniye|ji namaskar|madam ek minute|namaste (?:sir|ma'am)|"
                           r"sir ek minute suniye|dhyan se suniye)\s*", re.I)
        filler = re.compile(r"\s*(?:aap sun rahe hain na\?|feedback de dena\.)\s*", re.I)
        seen, out = set(), []
        with open(a.hinglish_calls, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                t = r["text"].strip()
                if t in seen:
                    continue
                seen.add(t)
                core = filler.sub(" ", greet.sub("", t)).strip().lower()
                out.append([t, int(r["label"]), "hinglish", "calls:" + core[:120]])
        write("hinglish_calls.csv", out)


if __name__ == "__main__":
    main()
