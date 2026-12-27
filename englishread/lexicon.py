"""词汇等级、词形还原与英汉词典数据访问层。"""

from __future__ import annotations

import csv
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Optional

CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")
CEFR_INDEX = {level: i + 1 for i, level in enumerate(CEFR_ORDER)}
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

_PENN_TO_WN = {"J": "a", "V": "v", "N": "n", "R": "r"}
_CONTRACTION_BASE = {
    "n't": "not", "'s": "is", "'re": "are", "'ve": "have", "'ll": "will", "'d": "would", "'m": "am",
}


@dataclass(frozen=True)
class WordLevel:
    lemma: str
    level: str
    level_num: float
    frequency: int
    pos: str
    source: str


@dataclass(frozen=True)
class DictionaryEntry:
    word: str
    phonetic: str = ""
    pos: str = ""
    zh: str = ""
    en_def: str = ""
    example: str = ""
    source: str = ""

    @property
    def found(self) -> bool:
        return bool(self.zh or self.en_def or self.phonetic)


def normalize_phonetic(value: str) -> str:
    """统一音标展示格式：非空音标一律以 /.../ 包裹。

    Word Atlas 音标已带斜杠；ECDICT 音标为旧式 IPA 且不带斜杠（如 ``wә:k``）。
    仅在展示层补齐斜杠，不改写音标符号本身，也不改动数据文件与等级计算。
    """
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("/") and value.endswith("/"):
        return value
    return f"/{value.strip('/')}/"


@lru_cache(maxsize=1)
def get_lexicon() -> "Lexicon":
    return Lexicon(DATA_DIR)


def pos_tag_tokens(words: list[str]) -> list[str]:
    """批量词性标注；NLTK 模型不可用时回退到规则推断。"""
    if not words:
        return []
    try:
        import nltk

        nltk.data.find("taggers/averaged_perceptron_tagger_eng")
        return [tag for _, tag in nltk.pos_tag(words)]
    except Exception:  # noqa: BLE001 - 允许离线无模型运行
        return [_rule_based_pos(w) for w in words]


def _rule_based_pos(word: str) -> str:
    w = word.lower()
    if w.endswith("ing"):
        return "VBG"
    if w.endswith("ed"):
        return "VBD"
    if w.endswith("ly"):
        return "RB"
    if w.endswith(("tion", "sion", "ment", "ness", "ity", "ship", "er", "or")):
        return "NN"
    if w.endswith(("ous", "ful", "ive", "able", "ible", "al", "ic", "less")):
        return "JJ"
    if w.endswith("s") and len(w) > 3:
        return "NNS"
    return "NN"


class Lexicon:
    """加载精简词库并提供词形还原、等级查询与词典查询。"""

    def __init__(self, data_dir: str = DATA_DIR) -> None:
        self.data_dir = data_dir
        self.lemma_map: dict[str, str] = {}
        self.cefr_by_lemma: dict[str, list[WordLevel]] = {}
        self.dictionary: dict[str, DictionaryEntry] = {}
        self._load()

    def _load(self) -> None:
        lemma_path = os.path.join(self.data_dir, "lemmas.tsv")
        if os.path.exists(lemma_path):
            with open(lemma_path, encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f, delimiter="\t")
                for row in reader:
                    self.lemma_map[row["surface"]] = row["lemma"]

        cefr_path = os.path.join(self.data_dir, "cefr_lexicon.csv")
        if os.path.exists(cefr_path):
            with open(cefr_path, encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    entry = WordLevel(
                        lemma=row["lemma"],
                        level=row["level"],
                        level_num=float(row["level_num"]),
                        frequency=int(row["frequency"]),
                        pos=row["pos"],
                        source=row["source"],
                    )
                    self.cefr_by_lemma.setdefault(entry.lemma, []).append(entry)

        dict_path = os.path.join(self.data_dir, "dictionary.csv")
        if os.path.exists(dict_path):
            with open(dict_path, encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    self.dictionary[row["word"]] = DictionaryEntry(
                        word=row["word"],
                        phonetic=normalize_phonetic(row["phonetic"]),
                        pos=row["pos"],
                        zh=row["zh"],
                        en_def=row["en_def"],
                        example=row["example"],
                        source=row["source"],
                    )

    def lemmatize(self, surface: str, tag: Optional[str] = None) -> str:
        """将词形还原为原形：优先使用 BNC 词形表，其次 WordNet。"""
        word = surface.lower().replace("’", "'").strip("'-")
        if not word or not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", word):
            return word

        if word in self.lemma_map:
            return self.lemma_map[word]

        for suffix, base in _CONTRACTION_BASE.items():
            if word.endswith(suffix) and len(word) > len(suffix) + 1:
                return word[: -len(suffix)]

        try:
            from nltk.stem import WordNetLemmatizer

            wn_pos = _PENN_TO_WN.get(tag[0].upper(), "n") if tag else "n"
            lemmatizer = WordNetLemmatizer()
            result = lemmatizer.lemmatize(word, wn_pos)
            return result or word
        except Exception:  # noqa: BLE001
            return word

    def level_of(self, lemma: str, tag: Optional[str] = None) -> Optional[WordLevel]:
        """查询词汇 CEFR 等级；未收录或低置信度返回 None（标记为未知/待确认）。"""
        candidates = self.cefr_by_lemma.get(lemma.lower())
        if not candidates:
            return None
        if tag:
            # 优先匹配词性大类（名词/动词/形容词/副词）
            grouped = [c for c in candidates if c.pos[0] == tag[0]]
            if grouped:
                return max(grouped, key=lambda c: c.frequency)
        return max(candidates, key=lambda c: c.frequency)

    def entry_of(self, lemma: str) -> DictionaryEntry:
        key = lemma.lower()
        if key in self.dictionary:
            return self.dictionary[key]
        # 部分变形词本身在 ECDICT 中带有释义（如 walked）
        return DictionaryEntry(word=key)

    def stats(self) -> dict[str, int]:
        return {
            "lemma_words": len(self.cefr_by_lemma),
            "cefr_entries": sum(len(v) for v in self.cefr_by_lemma.values()),
            "dictionary_words": len(self.dictionary),
            "inflection_rules": len(self.lemma_map),
        }
