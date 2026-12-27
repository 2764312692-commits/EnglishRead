"""基础文本统计：词数、句数、平均句长、平均词长、句子与词形偏移。"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from typing import Any, Optional

_WORD_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
_FALLBACK_SENTENCE_RE = re.compile(r"[^.!?\n]+(?:[.!?]+|$)", re.MULTILINE)
_PUNKT: Any = None
_PUNKT_LOADED = False


@dataclass(frozen=True)
class WordToken:
    """保留原文位置的英文词形。"""

    surface: str
    start: int
    end: int
    sentence_index: int

    @property
    def normalized(self) -> str:
        return self.surface.lower().replace("’", "'")


def _get_punkt() -> Optional[Any]:
    global _PUNKT, _PUNKT_LOADED
    if _PUNKT_LOADED:
        return _PUNKT
    _PUNKT_LOADED = True
    try:
        import nltk

        _PUNKT = nltk.data.load("tokenizers/punkt_tab/english/")
    except Exception:  # noqa: BLE001 - 无 NLTK 数据时回退到规则切分
        _PUNKT = None
    return _PUNKT


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """返回句子在原文中的 (start, end) 偏移区间。"""
    punkt = _get_punkt()
    if punkt is not None:
        spans = [(int(s), int(e)) for s, e in punkt.span_tokenize(text)]
        if spans:
            return spans
    return [(m.start(), m.end()) for m in _FALLBACK_SENTENCE_RE.finditer(text) if text[m.start():m.end()].strip()]


def word_tokens(text: str) -> list[WordToken]:
    """提取所有英文词的原文偏移与所属句子编号。"""
    spans = sentence_spans(text)
    starts = [s for s, _ in spans]
    tokens: list[WordToken] = []
    for match in _WORD_RE.finditer(text):
        if text[match.start():match.end()].strip():
            sentence_index = max(0, bisect.bisect_right(starts, match.start()) - 1)
            tokens.append(WordToken(match.group(0), match.start(), match.end(), sentence_index))
    return tokens


def basic_statistics(text: str) -> dict[str, Any]:
    """计算基础统计指标（全部来自真实文本，不含硬编码数值）。"""
    tokens = word_tokens(text)
    sentences = sentence_spans(text)
    words = [t.normalized for t in tokens]
    word_count = len(words)
    sentence_count = len(sentences)
    unique_count = len(set(words))

    sentence_lengths = [len([t for t in tokens if s <= t.start < e]) for s, e in sentences]
    sentence_lengths = [n for n in sentence_lengths if n > 0]
    word_lengths = [len(w) for w in words]

    return {
        "word_count": word_count,
        "sentence_count": sentence_count,
        "unique_word_count": unique_count,
        "avg_sentence_length": round(sum(sentence_lengths) / len(sentence_lengths), 2) if sentence_lengths else 0.0,
        "avg_word_length": round(sum(word_lengths) / len(word_lengths), 2) if word_lengths else 0.0,
        "lexical_diversity": round(unique_count / word_count, 3) if word_count else 0.0,
        "longest_sentence_words": max(sentence_lengths) if sentence_lengths else 0,
        "paragraph_count": len([p for p in text.split("\n") if p.strip()]),
        "character_count": len(text),
    }
