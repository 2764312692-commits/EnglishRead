"""超目标水平词汇识别、原文高亮与生词表数据构建。"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from typing import Optional

from englishread.analyzer import AnalysisResult
from englishread.lexicon import CEFR_INDEX, DictionaryEntry


@dataclass
class VocabularyItem:
    lemma: str
    level: str
    level_num: float
    frequency: int
    count: int
    occurrences: list[tuple[int, int, str]]
    phonetic: str = ""
    pos: str = ""
    zh: str = ""
    en_def: str = ""
    example: str = ""
    source: str = ""
    dict_source: str = ""
    number: int = 0

    @property
    def has_example(self) -> bool:
        return bool(self.example)

    @property
    def has_zh(self) -> bool:
        return bool(self.zh)


@dataclass
class UnknownItem:
    lemma: str
    count: int
    occurrences: list[tuple[int, int, str]]
    pos: str = ""


@dataclass
class AnnotationSelection:
    target_level: str
    over_level: list[VocabularyItem]
    unknown: list[UnknownItem]
    over_level_token_count: int
    unknown_token_count: int
    lemma_to_item: dict[str, VocabularyItem] = field(default_factory=dict)


def _is_proper_noun(token) -> bool:
    return (
        token.pos == "NNP"
        or (token.surface[:1].isupper() and token.pos in {"NNP", "NNPS"})
        or len(token.lemma) <= 1
    )


def select_vocabulary(result: AnalysisResult, target_level: str) -> AnnotationSelection:
    """按目标水平筛选超出等级的词汇与未知词，按词形还原结果保持一致标注。"""
    threshold = CEFR_INDEX[target_level]
    over: dict[str, VocabularyItem] = {}
    unknown: dict[str, UnknownItem] = {}

    for tok in result.tokens:
        occurrence = (tok.start, tok.end, tok.surface)
        if tok.known and tok.level_num is not None and tok.level_num > threshold:
            if tok.level and tok.level in over:
                item = over[tok.lemma]
                item.count += 1
                item.occurrences.append(occurrence)
            else:
                entry: DictionaryEntry = tok.dictionary or DictionaryEntry(word=tok.lemma)
                over[tok.lemma] = VocabularyItem(
                    lemma=tok.lemma,
                    level=tok.level or "待确认",
                    level_num=tok.level_num or 0.0,
                    frequency=tok.frequency,
                    count=1,
                    occurrences=[occurrence],
                    phonetic=entry.phonetic,
                    pos=entry.pos or tok.pos,
                    zh=entry.zh,
                    en_def=entry.en_def,
                    example=entry.example,
                    source=tok.source,
                    dict_source=entry.source,
                )
        elif not tok.known:
            if _is_proper_noun(tok):
                continue
            if tok.lemma in unknown:
                unknown[tok.lemma].count += 1
                unknown[tok.lemma].occurrences.append(occurrence)
            else:
                unknown[tok.lemma] = UnknownItem(
                    lemma=tok.lemma, count=1, occurrences=[occurrence], pos=tok.pos,
                )

    over_items = sorted(over.values(), key=lambda item: item.occurrences[0][0])
    for number, item in enumerate(over_items, start=1):
        item.number = number
    unknown_items = sorted(unknown.values(), key=lambda item: item.occurrences[0][0])
    return AnnotationSelection(
        target_level=target_level,
        over_level=over_items,
        unknown=unknown_items,
        over_level_token_count=sum(item.count for item in over_items),
        unknown_token_count=sum(item.count for item in unknown_items),
        lemma_to_item={item.lemma: item for item in over_items},
    )


def render_highlighted_html(
    text: str, selection: AnnotationSelection, selected_lemma: Optional[str] = None
) -> str:
    """生成原文高亮 HTML：同词形同编号，未知词单独灰色标注。"""
    spans: list[tuple[int, int, str, str, str, str, int]] = []
    for item in selection.over_level:
        for start, end, surface in item.occurrences:
            tip = f"{item.number}. {item.lemma} [{item.level}] {item.zh or item.en_def or '点击查看释义'}"
            spans.append((start, end, surface, "er-word", tip, item.lemma, item.number))
    for item in selection.unknown:
        for start, end, surface in item.occurrences:
            spans.append((start, end, surface, "er-unknown", "词库未收录 / 待确认，不能直接判为高等级词", item.lemma, 0))
    spans.sort(key=lambda x: x[0])

    parts: list[str] = []
    cursor = 0
    for start, end, surface, css_class, tip, lemma, number in spans:
        if start < cursor:
            continue
        parts.append(html.escape(text[cursor:start]).replace("\n", "<br>"))
        escaped = html.escape(surface)
        if css_class == "er-word":
            selected = " er-selected" if selected_lemma and selected_lemma == lemma else ""
            parts.append(
                f'<span class="er-word{selected}" data-lemma="{html.escape(lemma)}" '
                f'title="{html.escape(tip)}">{escaped}<sup>{number}</sup></span>'
            )
        else:
            parts.append(f'<span class="er-unknown" title="{html.escape(tip)}">{escaped}</span>')
        cursor = end
    parts.append(html.escape(text[cursor:]).replace("\n", "<br>"))
    return "".join(parts)
