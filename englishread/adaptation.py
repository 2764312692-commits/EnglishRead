"""目标水平适配分析：基于覆盖率、超纲词负荷与复杂句给出数据化建议。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from englishread.analyzer import AnalysisResult, CEFR_INDEX, SentenceInfo
from englishread.annotator import AnnotationSelection

COVERAGE_INDEPENDENT = 95.0
COVERAGE_WITH_GLOSSARY = 88.0
OVER_RATIO_INDEPENDENT = 0.05
OVER_RATIO_WITH_GLOSSARY = 0.12
COMPLEX_RATIO_INDEPENDENT = 0.35


@dataclass
class DifficultSentence:
    index: int
    text: str
    word_count: int
    markers: list[str]
    over_level_count: int
    score: float


@dataclass
class AdaptationReport:
    target_level: str
    suitable: bool
    label: str
    coverage: float
    over_level_types: int
    over_level_tokens: int
    over_level_ratio: float
    needs_glossary: bool
    difficult_sentences: list[DifficultSentence]
    reasons: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    thresholds: dict[str, Any] = field(default_factory=dict)
    coverage_exact: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_level": self.target_level,
            "suitable": self.suitable,
            "label": self.label,
            "coverage": self.coverage,
            "coverage_exact": round(self.coverage_exact, 2),
            "over_level_types": self.over_level_types,
            "over_level_tokens": self.over_level_tokens,
            "over_level_ratio": round(self.over_level_ratio * 100, 1),
            "needs_glossary": self.needs_glossary,
            "difficult_sentences": [d.__dict__ for d in self.difficult_sentences],
            "reasons": self.reasons,
            "suggestions": self.suggestions,
        }


def _rank_difficult_sentences(result: AnalysisResult, selection: AnnotationSelection, limit: int = 5) -> list[DifficultSentence]:
    over_spans = {span for item in selection.over_level for span in item.occurrences}
    scored: list[DifficultSentence] = []
    for sentence in result.sentences:
        over_count = sum(1 for start, _, _ in over_spans if sentence.start <= start < sentence.end)
        score = sentence.word_count + 3 * len(sentence.markers) + 2 * over_count
        scored.append(DifficultSentence(
            index=sentence.index + 1,
            text=sentence.text,
            word_count=sentence.word_count,
            markers=sentence.markers,
            over_level_count=over_count,
            score=round(score, 1),
        ))
    scored.sort(key=lambda s: s.score, reverse=True)
    return scored[:limit]


def analyze_fit(result: AnalysisResult, selection: AnnotationSelection) -> AdaptationReport:
    """根据可量化指标生成适配结论与教学建议。"""
    target = selection.target_level
    target_idx = CEFR_INDEX[target]
    coverage = result.vocabulary["coverage_by_level"][target]
    exact_coverage = 100.0 * sum(
        1 for t in result.tokens if t.level_num is not None and t.level_num <= target_idx
    ) / max(1, result.word_count)
    over_types = len(selection.over_level)
    over_tokens = selection.over_level_token_count
    ratio = over_tokens / max(1, result.word_count)
    complex_ratio = result.syntax["complex_sentence_ratio"]
    unknown_types = len(selection.unknown)
    est_level = result.cefr_estimate["level"]

    independent = (coverage >= COVERAGE_INDEPENDENT and ratio <= OVER_RATIO_INDEPENDENT
                   and complex_ratio <= COMPLEX_RATIO_INDEPENDENT)
    with_glossary = coverage >= COVERAGE_WITH_GLOSSARY and ratio <= OVER_RATIO_WITH_GLOSSARY

    if independent:
        suitable, label = True, "适合该水平学生独立阅读"
    elif with_glossary:
        # 「需辅助」的原因要写清楚：是缺词汇注释、复杂句偏多，还是两者兼有
        needs_vocab = coverage < COVERAGE_INDEPENDENT or ratio > OVER_RATIO_INDEPENDENT
        complex_high = complex_ratio > COMPLEX_RATIO_INDEPENDENT
        if needs_vocab and complex_high:
            label = "基本适合，建议配合词汇注释与长难句讲解使用"
        elif needs_vocab:
            label = "基本适合，建议配合词汇注释使用"
        else:
            label = "基本适合，但复杂句偏多，建议配合长难句讲解或拆句使用"
        suitable = True
    else:
        suitable, label = False, "不建议直接用于该水平，建议更换文本或提供完整注释/改写"

    needs_glossary = over_types >= 5 or coverage < COVERAGE_INDEPENDENT
    difficult = [d for d in _rank_difficult_sentences(result, selection) if d.markers or d.word_count > 25 or d.over_level_count >= 2]
    if not difficult:
        difficult = _rank_difficult_sentences(result, selection, limit=2)

    reasons = [
        f"目标水平 {target} 及以下词汇覆盖率 {coverage}%（按全部词次计，未知词计入未覆盖），"
        f"{'达到' if coverage >= COVERAGE_INDEPENDENT else '低于'} 95% 的独立阅读参考线"
        f"{'' if coverage >= COVERAGE_INDEPENDENT else f'（差 {COVERAGE_INDEPENDENT - coverage:.1f} 个百分点）'}。",
        f"超出 {target} 的词汇共 {over_types} 种、{over_tokens} 词次，占全文 {ratio * 100:.1f}%"
        f"（独立阅读建议 ≤{OVER_RATIO_INDEPENDENT * 100:.0f}%，配合注释建议 ≤{OVER_RATIO_WITH_GLOSSARY * 100:.0f}%）。",
        f"系统估计全文难度约 {est_level}（{result.cefr_estimate['score']}/6），"
        f"{'与目标水平基本匹配' if CEFR_INDEX[est_level] <= target_idx else f'高于目标水平 {CEFR_INDEX[est_level] - target_idx} 个等级'}。",
        f"复杂句 {result.syntax['complex_sentence_count']} 句，占比 {result.syntax['complex_sentence_ratio'] * 100:.1f}%，"
        f"识别从句/连词标记 {result.syntax['subordinate_clause_count']} 处，长句（>25 词）{result.syntax['long_sentence_count']} 句；"
        f"T-unit 近似 {result.syntax['tunit_count']} 个、平均长度 {result.syntax['avg_tunit_length']} 词，"
        f"从句比例 {result.syntax['subordinate_clause_ratio'] * 100:.1f}%（按规则近似切分）。",
    ]
    if unknown_types:
        reasons.append(f"另有 {unknown_types} 种词库未收录词标记为「待确认」，未直接判定为高等级词，建议教师人工核对。")

    suggestions: list[str] = []
    if needs_glossary:
        top_words = sorted(selection.over_level, key=lambda i: (-i.count, -i.level_num))[:6]
        if top_words:
            word_list = "、".join(f"{i.lemma}（{i.level}，{i.count}次）" for i in top_words)
            suggestions.append(f"建议教师提供词汇注释，优先预教高频超纲词：{word_list}。")
        else:
            # 覆盖率偏低但无超纲词：缺口来自未收录/待确认词，不能编造超纲词清单
            unknown_sample = "、".join(u.lemma for u in selection.unknown[:5])
            suggestions.append(
                f"覆盖率 {coverage}% 低于参考线，但未检出确定的超纲词；缺口主要来自 {unknown_types} 种词库未收录/待确认词"
                f"（{unknown_sample}{' 等' if unknown_types > 5 else ''}），建议教师先人工确认这些词的等级与释义。"
            )
    else:
        suggestions.append("超纲词数量较少，可仅对个别生词提供随文注释，不必制作完整生词表。")

    if difficult:
        top = difficult[0]
        suggestions.append(
            f"第 {top.index} 句含 {top.word_count} 词、{len(top.markers)} 处从句标记、{top.over_level_count} 个超纲词，"
            f"可作为课堂长难句讲解重点。"
        )
    if ratio > OVER_RATIO_WITH_GLOSSARY or coverage < COVERAGE_WITH_GLOSSARY:
        suggestions.append(
            f"覆盖率 {coverage}% 低于配合注释的参考线 {COVERAGE_WITH_GLOSSARY}%，"
            f"若用于课后自主阅读，建议降低文本难度或分段提供双语导读。"
        )
    if complex_ratio > COMPLEX_RATIO_INDEPENDENT:
        suggestions.append(
            f"复杂句比例 {complex_ratio * 100:.1f}% 高于 {COMPLEX_RATIO_INDEPENDENT * 100:.0f}%，"
            "建议对含多个从句的句子进行拆句改写或增加句法讲解。"
        )
    suggestions.append("本适配结论依据本地词表与规则计算，仅供教学选材参考，请结合学生实际词汇量复核。")

    return AdaptationReport(
        target_level=target,
        suitable=suitable,
        label=label,
        coverage=coverage,
        over_level_types=over_types,
        over_level_tokens=over_tokens,
        over_level_ratio=ratio,
        needs_glossary=needs_glossary,
        difficult_sentences=difficult,
        reasons=reasons,
        suggestions=suggestions,
        thresholds={
            "independent_coverage": COVERAGE_INDEPENDENT,
            "glossary_coverage": COVERAGE_WITH_GLOSSARY,
            "independent_over_ratio": OVER_RATIO_INDEPENDENT,
            "glossary_over_ratio": OVER_RATIO_WITH_GLOSSARY,
            "independent_complex_ratio": COMPLEX_RATIO_INDEPENDENT,
        },
        coverage_exact=exact_coverage,
    )
