"""从公开原始数据构建 EnglishRead 精简词库。

数据来源（详见 docs/DATA_SOURCES.md）：
- Words-CEFR-Dataset (MIT): word_cefr_minified.db
- Word Atlas (CC BY 4.0): word-atlas.json
- ECDICT (MIT): ecdict.csv, lemma.en.txt

运行：python scripts/build_data.py
"""

from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
from collections import defaultdict
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data")

CEFR_LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]
MAIN_POS = {"NN", "NNS", "NNP", "VB", "VBD", "VBG", "VBN", "VBZ", "JJ", "JJR", "JJS", "RB", "RBR", "RBS", "IN", "CC", "DT", "PRP", "PRP$", "MD", "CD", "WRB", "WDT", "WP", "TO", "UH"}
# level=6.0 在 Words-CEFR-Dataset 中同时表示 C2 与“未匹配时的上限”，因此仅保留
# 有足够词频支撑的 6.0 条目，其余归为“待确认”，避免把低频未知词误判为 C2。
C2_MIN_FREQUENCY = 1_000_000


def level_label(num: float) -> str:
    idx = min(5, max(0, int(round(num)) - 1))
    return CEFR_LEVELS[idx]


def _clean_zh(text: str) -> str:
    lines = [ln.strip() for ln in text.split("\\n") if ln.strip()]
    lines = [ln for ln in lines if not ln.startswith("[") and not ln.startswith("(")]
    return "；".join(lines[:2])[:140]


def _parse_pos_from_zh(text: str) -> str:
    first = text.split("\\n")[0].strip()
    m = re.match(r"^([a-zA-Z]+\.)\s*", first)
    if m:
        return m.group(1)
    return ""


def _read_ecdict() -> dict[str, dict[str, Any]]:
    path = os.path.join(RAW, "ecdict.csv")
    data: dict[str, dict[str, Any]] = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            word = row["word"].strip().lower()
            if not word or not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", word):
                continue
            data[word] = {
                "phonetic": row["phonetic"].strip(),
                "zh": _clean_zh(row["translation"]),
                "pos": _parse_pos_from_zh(row["translation"]),
                "en_def": row["definition"].split("\\n")[0].strip()[:160],
                "bnc": int(row["bnc"] or 0),
                "frq": int(row["frq"] or 0),
                "exchange": row["exchange"].strip(),
            }
    return data


def _read_atlas() -> dict[str, dict[str, Any]]:
    path = os.path.join(RAW, "word-atlas.json")
    with open(path, encoding="utf-8") as f:
        items = json.load(f)
    data: dict[str, dict[str, Any]] = {}
    for item in items:
        word = item["w"].strip().lower()
        senses = item.get("senses") or []
        examples = item.get("ex") or []
        data[word] = {
            "cefr": item.get("cefr", ""),
            "ipa": item.get("uk") or item.get("us") or "",
            "pos": " / ".join(dict.fromkeys(s.get("pos", "") for s in senses if s.get("pos"))),
            "zh": "；".join(s.get("zh", "") for s in senses[:2])[:140],
            "en_def": senses[0].get("en", "") if senses else "",
            "example": examples[0].get("en", "") if examples else "",
            "source": "Word Atlas (CC BY 4.0)",
        }
    return data


def _read_cefr_db() -> list[dict[str, Any]]:
    path = os.path.join(RAW, "word_cefr_minified.db")
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    query = """
        SELECT w.word, l.word, pt.tag, wp.frequency_count, wp.level
        FROM word_pos wp
        JOIN words w ON w.word_id = wp.word_id
        JOIN pos_tags pt ON pt.tag_id = wp.pos_tag_id
        LEFT JOIN words l ON l.word_id = wp.lemma_word_id
    """
    rows: list[dict[str, Any]] = []
    for word, lemma, tag, freq, level in cur.execute(query):
        if not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", word.lower()):
            continue
        if tag not in MAIN_POS:
            continue
        if level >= 5.95 and freq < C2_MIN_FREQUENCY:
            continue  # 低置信度的 6.0 上限，视为待确认而非 C2
        rows.append({
            "word": word.lower(),
            "lemma": (lemma or word).lower(),
            "pos": tag,
            "frequency": int(freq),
            "level_num": round(float(level), 2),
            "level": level_label(float(level)),
            "source": "Words-CEFR-Dataset (MIT)",
        })
    conn.close()
    return rows


def _build_lemmas(ecdict: dict[str, dict[str, Any]]) -> None:
    lemma_scores: dict[tuple[str, str], int] = {}
    path = os.path.join(RAW, "lemma.en.txt")
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith(";"):
                continue
            if "->" not in line:
                continue
            left, right = line.split("->", 1)
            lemma = left.split("/")[0].strip().lower()
            freq = int(left.split("/")[1]) if "/" in left and left.split("/")[1].isdigit() else 0
            for token in right.split(","):
                token = token.strip().strip("'").lower()
                if token and re.fullmatch(r"[a-z]+(?:'[a-z]+)?", token) and lemma:
                    key = (token, lemma)
                    lemma_scores[key] = max(lemma_scores.get(key, 0), freq)

    for word, entry in ecdict.items():
        ex = entry["exchange"]
        for part in ex.split("/"):
            if part.startswith("0:"):
                lemma = part[2:].strip().lower()
                if re.fullmatch(r"[a-z]+(?:'[a-z]+)?", lemma) and lemma != word:
                    key = (word, lemma)
                    lemma_scores[key] = max(lemma_scores.get(key, 0), 100_000)

    best: dict[str, tuple[int, str]] = {}
    for token, lemma, freq in ((t, l, s) for (t, l), s in lemma_scores.items()):
        if token == lemma:
            continue
        if token not in best or freq > best[token][0]:
            best[token] = (freq, lemma)

    out_path = os.path.join(OUT, "lemmas.tsv")
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        f.write("surface\tlemma\n")
        for token in sorted(best):
            f.write(f"{token}\t{best[token][1]}\n")
    print(f"lemmas.tsv: {len(best)} 条词形映射")


def main() -> None:
    required = ["word_cefr_minified.db", "word-atlas.json", "ecdict.csv", "lemma.en.txt"]
    missing = [name for name in required if not os.path.exists(os.path.join(RAW, name))]
    if missing:
        raise FileNotFoundError(f"缺少原始数据文件 {missing}，请先按 docs/DATA_SOURCES.md 下载到 data/raw/")

    ecdict = _read_ecdict()
    atlas = _read_atlas()
    cefr_rows = _read_cefr_db()
    print(f"原始数据：ECDICT {len(ecdict)} 词，Word Atlas {len(atlas)} 词，CEFR DB 合格条目 {len(cefr_rows)} 条")

    _build_lemmas(ecdict)

    # 1. 合并 CEFR 词表：Word Atlas 的人工分级优先，其余采用 CEFR-J 派生等级
    lexicon: dict[tuple[str, str], dict[str, Any]] = {}
    for row in cefr_rows:
        key = (row["lemma"], row["pos"])
        if key not in lexicon or row["frequency"] > lexicon[key]["frequency"]:
            lexicon[key] = row
    for word, item in atlas.items():
        if item["cefr"] not in CEFR_LEVELS:
            continue
        num = CEFR_LEVELS.index(item["cefr"]) + 1
        # 覆盖该词所有词性条目，保证不同 POS 下的等级一致（以 Word Atlas 为准）
        existing = [k for k in lexicon if k[0] == word]
        if existing:
            for k in existing:
                lexicon[k].update({"level": item["cefr"], "level_num": num, "source": "Word Atlas + CEFR-J"})
        else:
            lexicon[(word, "NN")] = {
                "word": word, "lemma": word, "pos": "NN", "frequency": 0,
                "level_num": num, "level": item["cefr"], "source": "Word Atlas (CC BY 4.0)",
            }

    lexicon_path = os.path.join(OUT, "cefr_lexicon.csv")
    with open(lexicon_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["lemma", "pos", "level", "level_num", "frequency", "source"])
        for key in sorted(lexicon):
            r = lexicon[key]
            writer.writerow([r["lemma"], r["pos"], r["level"], r["level_num"], r["frequency"], r["source"]])
    unique_lemmas = len({k[0] for k in lexicon})
    print(f"cefr_lexicon.csv: {len(lexicon)} 条，{unique_lemmas} 个原形词")

    # 2. 词典数据：覆盖词库中的词 + ECDICT 常见词（bnc/frq 前 4 万）
    candidate_words = {k[0] for k in lexicon} | set(atlas.keys())
    for word, entry in ecdict.items():
        if (0 < entry["bnc"] <= 40000) or (0 < entry["frq"] <= 40000):
            candidate_words.add(word)

    dict_path = os.path.join(OUT, "dictionary.csv")
    with open(dict_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["word", "phonetic", "pos", "zh", "en_def", "example", "bnc", "frq", "source"])
        for word in sorted(candidate_words):
            a = atlas.get(word)
            e = ecdict.get(word)
            if not a and not e:
                continue
            phonetic = a["ipa"] if a and a["ipa"] else (e["phonetic"] if e else "")
            pos = (a["pos"] if a and a["pos"] else "") or (e["pos"] if e else "")
            zh = (a["zh"] if a and a["zh"] else "") or (e["zh"] if e else "")
            en_def = (a["en_def"] if a and a["en_def"] else "") or (e["en_def"] if e else "")
            example = a["example"] if a else ""
            source = "Word Atlas + ECDICT" if (a and e) else ("Word Atlas (CC BY 4.0)" if a else "ECDICT (MIT)")
            writer.writerow([
                word, phonetic, pos, zh, en_def, example,
                e["bnc"] if e else 0, e["frq"] if e else 0, source,
            ])
    print(f"dictionary.csv: {len(candidate_words)} 词")


if __name__ == "__main__":
    main()
