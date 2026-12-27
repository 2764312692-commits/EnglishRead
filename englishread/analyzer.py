"""英文阅读文本难度分析：词汇等级、句法复杂度、可读性与 CEFR 近似估计。"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from englishread.basic_stats import basic_statistics, sentence_spans, word_tokens
from englishread.lexicon import CEFR_INDEX, CEFR_ORDER, DictionaryEntry, Lexicon, WordLevel, get_lexicon, pos_tag_tokens

SUBORDINATORS = {
    "because", "although", "though", "while", "whereas", "since", "unless", "until",
    "after", "before", "when", "whenever", "if", "whether", "as", "that", "once",
    "provided", "except", "despite",
}
RELATIVE_PRONOUNS = {"which", "who", "whom", "whose", "where", "what", "whatever", "whoever"}
BE_VERBS = {"am", "is", "are", "was", "were", "be", "been", "being"}
COMPLEX_SUFFIXES = ("ion", "ement", "ous", "ful", "ive", "able", "ible", "ic", "ical", "ity", "ness", "ship", "ward")

# 句法判定用的词性集合（Penn Treebank 标签）
CLAUSE_FINITE_POS = {"VBZ", "VBP", "VBD", "MD"}          # 限定动词或情态动词
VERB_FORM_POS = {"VB", "VBD", "VBG", "VBN", "VBZ", "VBP"}
SUBJECT_START_POS = {"PRP", "PRP$", "DT", "NN", "NNS", "NNP", "NNPS"}
COORDINATORS = {"and", "but", "or", "so", "yet", "nor", "for"}
# 这些词既可作从属连词，也可作介词/副词（如 after lunch / once relied）
ADVERB_LIKE_SUBORDINATORS = {"after", "before", "since", "until", "when", "while", "once", "though", "although"}
# 分句边界标点：从句标记与其引导的限定动词之间出现这些标点时，不视为同一从句
BOUNDARY_CHARS = {",", ";", ":", "—"}


@dataclass
class AnalyzedToken:
    surface: str
    start: int
    end: int
    sentence_index: int
    lemma: str
    pos: str
    level: Optional[str] = None
    level_num: Optional[float] = None
    frequency: int = 0
    source: str = ""
    known: bool = False
    dictionary: Optional[DictionaryEntry] = None

    @property
    def normalized(self) -> str:
        return self.surface.lower().replace("’", "'")


@dataclass
class SentenceInfo:
    index: int
    text: str
    start: int
    end: int
    word_count: int
    markers: list[str] = field(default_factory=list)
    is_complex: bool = False
    passive_count: int = 0

    @property
    def is_long(self) -> bool:
        return self.word_count > 25


@dataclass
class EvidenceItem:
    indicator: str
    value: str
    implied_level: str
    weight: float
    note: str


@dataclass
class AnalysisResult:
    text: str
    basic: dict[str, Any]
    tokens: list[AnalyzedToken]
    sentences: list[SentenceInfo]
    vocabulary: dict[str, Any]
    syntax: dict[str, Any]
    readability: dict[str, Any]
    cefr_estimate: dict[str, Any]

    @property
    def word_count(self) -> int:
        return self.basic["word_count"]


def count_syllables(word: str) -> int:
    """英文音节数启发式估算（用于可读性指标，非词典精确音节数）。"""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = w.replace("eau", "o")  # beautiful / beautiful-like 中的 eau 读做一个元音
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def _band_from_value(value: float, thresholds: list[float]) -> float:
    """将连续数值按断点映射为 1..6 等级分（线性插值）。"""
    if value <= thresholds[0]:
        return 1.0
    for idx in range(len(thresholds) - 1):
        lo, hi = thresholds[idx], thresholds[idx + 1]
        if value <= hi:
            return 1.0 + idx + (value - lo) / (hi - lo)
    return 6.0


def _level_name(score: float) -> str:
    idx = min(5, max(0, int(round(score)) - 1))
    return CEFR_ORDER[idx]


def _has_boundary(text: str, left_end: int, right_start: int) -> bool:
    """两个相邻词之间是否夹有分句边界标点（逗号、分号、冒号、破折号）。"""
    return any(ch in BOUNDARY_CHARS for ch in text[left_end:right_start])


def _is_clause_marker_candidate(tok: AnalyzedToken) -> bool:
    """判断词形与词性是否具备引导从句的资格（尚未验证其后是否真的有分句）。"""
    norm = tok.normalized
    if norm == "as":
        return False
    if norm in SUBORDINATORS and tok.pos in {"IN", "CC", "RB", "DT"}:
        # 指示代词 that（如 than that of / that day）不引导从句
        if norm == "that" and tok.pos == "DT":
            return False
        return True
    if norm in RELATIVE_PRONOUNS and tok.pos in {"WDT", "WP", "WP$", "WRB", "IN"}:
        return True
    return False


def _finite_at(sentence_tokens: list[AnalyzedToken], j: int) -> bool:
    """判断第 j 个词是否为定式动词/情态动词。

    以词性标注为主；对标注器把第三人称单数动词误标为 JJ/NN/NNS 的情况
    （如 ... inevitably undermines memory 中 undermines 被标为 JJ）做形态回退：
    词形以 s 结尾，且前接副词/名词、后接名词/限定词等典型谓语环境。
    """
    tok = sentence_tokens[j]
    if tok.pos in CLAUSE_FINITE_POS:
        return True
    word = tok.normalized
    if (
        tok.pos in {"JJ", "NN", "NNS"}
        and len(word) > 3
        and word.endswith("s")
        and not word.endswith(("ss", "us", "is", "ous"))
        and j > 0
        and j + 1 < len(sentence_tokens)
    ):
        prev_pos = sentence_tokens[j - 1].pos
        next_pos = sentence_tokens[j + 1].pos
        if prev_pos in {"RB", "PRP", "NN", "NNS", "NNP"} and next_pos in {"NN", "NNS", "DT", "JJ", "RB", "IN", "TO", "RP"}:
            return True
    return False


def _introduces_clause(sentence_tokens: list[AnalyzedToken], text: str, i: int) -> bool:
    """检查从句标记之后是否紧跟一个含限定动词的分句。

    规则：从标记词向后扫描，遇到逗号/分号/冒号等边界即停止；在边界之前出现
    限定动词或情态动词才计为从句标记。这样可避免把 ``After lunch, we ...``
    中的介词 after、``than that of`` 中的指示代词 that 误判为从句。
    另：after/before/once 等词若紧跟动词形式（once relied / after finishing），
    按状语用法处理，不计为从句标记。
    """
    if i + 1 >= len(sentence_tokens):
        return False
    nxt = sentence_tokens[i + 1]
    if sentence_tokens[i].normalized in ADVERB_LIKE_SUBORDINATORS and nxt.pos in VERB_FORM_POS:
        return False
    for j in range(i + 1, len(sentence_tokens)):
        if _has_boundary(text, sentence_tokens[j - 1].end, sentence_tokens[j].start):
            return False
        if _finite_at(sentence_tokens, j):
            return True
    return False


def _current_clause_has_finite_verb(sentence_tokens: list[AnalyzedToken], text: str, i: int) -> bool:
    """并列连词之前当前分句内是否已有定式动词（用于区分并列分句与并列名词短语）。"""
    for j in range(i - 1, -1, -1):
        if j + 1 < i and _has_boundary(text, sentence_tokens[j].end, sentence_tokens[j + 1].start):
            break
        if _finite_at(sentence_tokens, j):
            return True
    return False


def _starts_coordinated_clause(sentence_tokens: list[AnalyzedToken], text: str, i: int) -> bool:
    """并列连词（and/but/or/so/yet/nor/for）是否引导一个新的独立分句（近似 T-unit 切分）。

    条件：连词前当前分句已有定式动词；连词后紧跟主语性成分（代词/限定词/名词），
    且其后 6 个词内（未遇到边界标点前）出现定式动词或情态动词。
    例：``..., and she encouraged us`` → 新 T-unit；``my books and walk to school`` → 否。
    """
    tok = sentence_tokens[i]
    if tok.normalized not in COORDINATORS or tok.pos != "CC":
        return False
    if i + 1 >= len(sentence_tokens):
        return False
    if not _current_clause_has_finite_verb(sentence_tokens, text, i):
        return False
    if sentence_tokens[i + 1].pos not in SUBJECT_START_POS:
        return False
    for j in range(i + 1, min(len(sentence_tokens), i + 7)):
        if j > i + 1 and _has_boundary(text, sentence_tokens[j - 1].end, sentence_tokens[j].start):
            return False
        if _finite_at(sentence_tokens, j):
            return True
    return False


def _detect_syntax(tokens: list[AnalyzedToken], spans: list[tuple[int, int]], text: str) -> tuple[list[SentenceInfo], dict[str, Any]]:
    by_sentence: dict[int, list[AnalyzedToken]] = {}
    for tok in tokens:
        by_sentence.setdefault(tok.sentence_index, []).append(tok)

    sentences: list[SentenceInfo] = []
    clause_markers_total = 0
    passive_total = 0
    coordinated_total = 0
    for idx, (start, end) in enumerate(spans):
        sentence_tokens = by_sentence.get(idx, [])
        if not sentence_tokens:
            continue
        markers: list[str] = []
        passive_count = 0
        for i, tok in enumerate(sentence_tokens):
            norm = tok.normalized
            if _is_clause_marker_candidate(tok) and _introduces_clause(sentence_tokens, text, i):
                markers.append(norm)
            if tok.pos == "VBN" and i > 0 and sentence_tokens[i - 1].normalized in BE_VERBS:
                passive_count += 1
            if _starts_coordinated_clause(sentence_tokens, text, i):
                coordinated_total += 1
        clause_markers_total += len(markers)
        passive_total += passive_count
        sentence = SentenceInfo(
            index=len(sentences),
            text=text[start:end].strip(),
            start=start,
            end=end,
            word_count=len(sentence_tokens),
            markers=markers,
            is_complex=bool(markers),
            passive_count=passive_count,
        )
        sentences.append(sentence)

    n_sent = len(sentences) or 1
    complex_count = sum(1 for s in sentences if s.is_complex)
    long_count = sum(1 for s in sentences if s.is_long)
    total_words = sum(s.word_count for s in sentences)
    # T-unit（最小终端单位）规则近似：每句至少 1 个，加上并列连词引导的独立分句
    tunit_count = len(sentences) + coordinated_total
    tunit_denom = tunit_count or 1
    clause_count = tunit_count + clause_markers_total
    return sentences, {
        "subordinate_clause_count": clause_markers_total,
        "complex_sentence_count": complex_count,
        "complex_sentence_ratio": round(complex_count / n_sent, 3),
        "avg_clauses_per_sentence": round(clause_markers_total / n_sent, 2),
        "long_sentence_count": long_count,
        "long_sentence_ratio": round(long_count / n_sent, 3),
        "passive_voice_count": passive_total,
        "coordinated_clause_count": coordinated_total,
        "tunit_count": tunit_count,
        "avg_tunit_length": round(total_words / tunit_denom, 2) if total_words else 0.0,
        "clause_count": clause_count,
        # 从句比例 = 从句数（从属/关系从句）/ 全部分句数（T-unit + 从句，近似）
        "subordinate_clause_ratio": round(clause_markers_total / clause_count, 3) if clause_count else 0.0,
        # 从句密度 = 从句数 / T-unit 数
        "clauses_per_tunit": round(clause_count / tunit_denom, 2) if total_words else 0.0,
    }


def _readability(tokens: list[AnalyzedToken], n_sent: int) -> dict[str, Any]:
    n_words = len(tokens)
    if n_words == 0 or n_sent == 0:
        return {
            "flesch_reading_ease": 0.0, "flesch_kincaid_grade": 0.0,
            "gunning_fog": 0.0, "avg_syllables_per_word": 0.0,
        }
    syllables = [count_syllables(t.normalized) for t in tokens]
    avg_syll = sum(syllables) / n_words
    asl = n_words / n_sent
    complex_words = sum(
        1 for t, syl in zip(tokens, syllables)
        if syl >= 3 and not t.normalized.endswith(COMPLEX_SUFFIXES) and t.normalized not in {"every", "different", "business"}
    )
    fre = 206.835 - 1.015 * asl - 84.6 * avg_syll
    fkgl = 0.39 * asl + 11.8 * avg_syll - 15.59
    fog = 0.4 * (asl + 100 * complex_words / n_words)
    return {
        "flesch_reading_ease": round(fre, 1),
        "flesch_kincaid_grade": round(fkgl, 1),
        "gunning_fog": round(fog, 1),
        "avg_syllables_per_word": round(avg_syll, 2),
    }


def _coverage_by_level(token_levels: list[Optional[int]]) -> dict[str, float]:
    n = len(token_levels) or 1
    result: dict[str, float] = {}
    for idx, label in enumerate(CEFR_ORDER, start=1):
        covered = sum(1 for lv in token_levels if lv is not None and lv <= idx)
        result[label] = round(100 * covered / n, 1)
    return result


def _estimate_cefr(
    vocab: dict[str, Any], syntax: dict[str, Any], readability: dict[str, Any], basic: dict[str, Any]
) -> dict[str, Any]:
    coverage = vocab["coverage_by_level"]
    coverage_95_level = 6
    for idx, label in enumerate(CEFR_ORDER, start=1):
        if coverage[label] >= 95.0:
            coverage_95_level = idx
            break
    content_avg = vocab["content_avg_cefr_num"]
    b2_plus = vocab["content_b2_plus_ratio"]
    content_score = 1.0 + 5.0 * min(1.0, max(0.0, (content_avg - 1.0) / 3.0))
    advanced_score = 1.0 + 5.0 * min(1.0, b2_plus / 0.5)
    vocab_score = 0.50 * content_score + 0.25 * advanced_score + 0.25 * coverage_95_level
    read_score = _band_from_value(readability["flesch_kincaid_grade"], [3, 5, 7, 9, 12, 15])
    length_score = _band_from_value(basic["avg_sentence_length"], [8, 12, 17, 23, 30, 40])
    complexity_score = 1.0 + 5.0 * min(1.0, syntax["complex_sentence_ratio"] / 0.6)
    syntax_score = 0.55 * length_score + 0.45 * complexity_score
    word_len_score = _band_from_value(basic["avg_word_length"], [4.0, 4.4, 4.8, 5.2, 5.7, 6.3])

    weights = {"vocab": 0.42, "readability": 0.23, "syntax": 0.23, "word_length": 0.12}
    total = (vocab_score * weights["vocab"] + read_score * weights["readability"]
             + syntax_score * weights["syntax"] + word_len_score * weights["word_length"])
    final_level = _level_name(total)

    word_count = basic["word_count"]
    if word_count < 60:
        confidence = "低（文本短，建议结合教师判断）"
    elif word_count < 150:
        confidence = "中"
    else:
        confidence = "较高"

    evidence = [
        EvidenceItem("实词等级 + B2以上实词比例 + 95% 覆盖率",
                     f"实词均值 {content_avg:.2f}；B2+ 实词 {b2_plus * 100:.1f}%；95% 覆盖需 {CEFR_ORDER[coverage_95_level - 1]}",
                     _level_name(vocab_score), weights["vocab"],
                     f"排除功能词干扰；未知词 {vocab['unknown_count']} 个按未覆盖计入分母"),
        EvidenceItem("Flesch-Kincaid 年级 / Fog 指数",
                     f"FK {readability['flesch_kincaid_grade']}；Fog {readability['gunning_fog']}",
                     _level_name(read_score), weights["readability"],
                     "基于句长与音节数的可读性公式，非 CEFR 经验映射"),
        EvidenceItem("句长与复杂句比例",
                     f"平均 {basic['avg_sentence_length']} 词/句；复杂句 {syntax['complex_sentence_ratio'] * 100:.1f}%",
                     _level_name(syntax_score), weights["syntax"],
                     f"识别从句/关系词标记 {syntax['subordinate_clause_count']} 处"),
        EvidenceItem("平均单词长度", f"{basic['avg_word_length']} 字母", _level_name(word_len_score),
                     weights["word_length"], "长词比例通常随文本等级上升"),
    ]
    return {
        "level": final_level,
        "level_num": CEFR_INDEX[final_level],
        "score": round(total, 2),
        "confidence": confidence,
        "evidence": [
            {"indicator": e.indicator, "value": e.value, "implied_level": e.implied_level,
             "weight": e.weight, "note": e.note}
            for e in evidence
        ],
        "disclaimer": "本等级为基于词汇频率/等级、句法与可读性公式的辅助近似估计，不是官方 CEFR 测评或标准化考试成绩。",
    }


def analyze_text(text: str, lexicon: Optional[Lexicon] = None) -> AnalysisResult:
    """对英文文本执行完整分析（所有数值均由输入文本实时计算）。"""
    lex = lexicon or get_lexicon()
    basic = basic_statistics(text)
    raw_tokens = word_tokens(text)
    spans = sentence_spans(text)
    words = [t.normalized for t in raw_tokens]
    tags = pos_tag_tokens(words)

    tokens: list[AnalyzedToken] = []
    level_counts: dict[str, int] = {lvl: 0 for lvl in CEFR_ORDER}
    unique_level_counts: dict[str, int] = {lvl: 0 for lvl in CEFR_ORDER}
    unknown_count = 0
    level_nums: list[float] = []
    content_level_nums: list[float] = []
    log_freqs: list[float] = []
    seen_lemmas: set[str] = set()
    content_pos = {"NN", "NNS", "NNP", "NNPS", "VB", "VBD", "VBG", "VBN", "VBZ",
                   "JJ", "JJR", "JJS", "RB", "RBR", "RBS", "CD"}

    for raw, tag in zip(raw_tokens, tags):
        lemma = lex.lemmatize(raw.normalized, tag)
        word_level: Optional[WordLevel] = lex.level_of(lemma, tag)
        entry = lex.entry_of(lemma) if word_level is not None else DictionaryEntry(word=lemma)
        analyzed = AnalyzedToken(
            surface=raw.surface,
            start=raw.start,
            end=raw.end,
            sentence_index=raw.sentence_index,
            lemma=lemma,
            pos=tag,
            level=word_level.level if word_level else None,
            level_num=word_level.level_num if word_level else None,
            frequency=word_level.frequency if word_level else 0,
            source=word_level.source if word_level else "",
            known=word_level is not None,
            dictionary=entry if entry.found else None,
        )
        tokens.append(analyzed)
        if word_level is not None:
            level_counts[word_level.level] += 1
            level_nums.append(word_level.level_num)
            if tag in content_pos:
                content_level_nums.append(word_level.level_num)
            if word_level.frequency > 0:
                log_freqs.append(math.log10(word_level.frequency + 1))
            if lemma not in seen_lemmas:
                unique_level_counts[word_level.level] += 1
        else:
            unknown_count += 1
        seen_lemmas.add(lemma)

    total_words = len(tokens) or 1
    known_tokens = len(level_nums)
    token_levels = [t.level_num for t in tokens]
    coverage = _coverage_by_level(token_levels)
    known_denom = known_tokens or 1
    coverage_known = {
        lvl: round(100 * sum(1 for lv in level_nums if lv <= CEFR_INDEX[lvl]) / known_denom, 1)
        for lvl in CEFR_ORDER
    }

    vocabulary = {
        "level_distribution": level_counts,
        "level_percentages": {lvl: round(100 * c / total_words, 1) for lvl, c in level_counts.items()},
        "unique_level_distribution": unique_level_counts,
        "unknown_count": unknown_count,
        "unknown_percentage": round(100 * unknown_count / total_words, 1),
        "known_percentage": round(100 * known_tokens / total_words, 1),
        "avg_cefr_num": round(sum(level_nums) / known_tokens, 2) if known_tokens else 0.0,
        "content_avg_cefr_num": round(sum(content_level_nums) / len(content_level_nums), 2) if content_level_nums else 0.0,
        "content_b2_plus_ratio": round(sum(1 for n in content_level_nums if n >= 4) / len(content_level_nums), 3) if content_level_nums else 0.0,
        "mean_log_frequency": round(sum(log_freqs) / len(log_freqs), 2) if log_freqs else 0.0,
        "coverage_by_level": coverage,
        "coverage_by_level_known_only": coverage_known,
    }

    sentences, syntax = _detect_syntax(tokens, spans, text)
    readability = _readability(tokens, len(sentences) or 1)
    estimate = _estimate_cefr(vocabulary, syntax, readability, basic)

    return AnalysisResult(
        text=text,
        basic=basic,
        tokens=tokens,
        sentences=sentences,
        vocabulary=vocabulary,
        syntax=syntax,
        readability=readability,
        cefr_estimate=estimate,
    )
