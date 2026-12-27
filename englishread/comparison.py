"""原文与调整后文本的对照评估。

统一使用同一套 analyze_text / select_vocabulary / analyze_fit 规则与同一目标
水平，输出百分点变化、逐项改善、剩余问题与判断依据，并校验文本简化过程中
核心信息、逻辑关系与数据是否得到保留。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from englishread.adaptation import (
    COVERAGE_INDEPENDENT,
    COVERAGE_WITH_GLOSSARY,
    COMPLEX_RATIO_INDEPENDENT,
    OVER_RATIO_INDEPENDENT,
    OVER_RATIO_WITH_GLOSSARY,
    AdaptationReport,
)
from englishread.analyzer import AnalysisResult, CEFR_INDEX, CEFR_ORDER
from englishread.annotator import AnnotationSelection

CONTENT_POS = {
    "NN", "NNS", "NNP", "NNPS", "VB", "VBD", "VBG", "VBN", "VBZ",
    "JJ", "JJR", "JJS", "RB", "RBR", "RBS", "CD",
}
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "of", "to", "in", "on", "at",
    "for", "with", "by", "from", "as", "is", "are", "was", "were", "be", "been",
    "have", "has", "had", "do", "does", "did", "it", "its", "this", "that",
    "these", "those", "he", "she", "they", "we", "you", "i", "his", "her",
    "their", "our", "my", "there", "here", "not", "no", "very", "can", "could",
    "will", "would", "should", "may", "might", "must", "than", "then", "so",
}
LOGICAL_MARKERS = (
    "although", "though", "because", "since", "unless", "while", "whereas",
    "however", "therefore", "moreover", "furthermore", "nevertheless",
    "consequently", "but", "yet", "so", "in addition", "for example",
    "as a result", "in contrast", "on the other hand", "before", "after",
    "first", "then", "finally", "when", "if",
)
NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?%?\b")


def exact_coverage(result: AnalysisResult, target_level: str) -> float:
    """按全部词次计算目标等级及以下的精确覆盖率（百分比）。

    未知/待确认词计入分母但不计入分子，与 analyze_fit 口径完全一致。

    Args:
        result: analyze_text 的结果。
        target_level: 目标 CEFR 等级。

    Returns:
        0–100 的百分比数值，保留两位小数。
    """
    target_idx = CEFR_INDEX[target_level]
    covered = sum(
        1 for t in result.tokens if t.level_num is not None and t.level_num <= target_idx
    )
    return round(100.0 * covered / max(1, result.word_count), 2)


def format_percent(value: float, digits: int = 2) -> str:
    """将百分比数值格式化为 ``75.20%``。"""
    return f"{value:.{digits}f}%"


def format_pp_delta(before_pct: float, after_pct: float, digits: int = 2) -> str:
    """将覆盖率等百分比差值格式化为百分点变化，如 ``+7.19 个百分点``。"""
    delta = after_pct - before_pct
    if abs(delta) < 10 ** (-digits) / 2:
        return f"0.{'0' * digits} 个百分点"
    return f"{delta:+.{digits}f} 个百分点"


def _content_lemmas(result: AnalysisResult) -> set[str]:
    """提取文本的实词原形集合，用于关键信息保留度检查。"""
    return {
        t.lemma for t in result.tokens
        if t.pos in CONTENT_POS and t.lemma not in STOPWORDS and len(t.lemma) > 2
    }


def _found_markers(text: str) -> set[str]:
    """返回文本中出现的逻辑连接词集合。"""
    normalized = re.sub(r"[^a-z\s]", " ", text.lower())
    normalized = re.sub(r"\s+", " ", normalized)
    return {
        marker for marker in LOGICAL_MARKERS
        if re.search(r"\b" + r"\s+".join(re.escape(w) for w in marker.split()) + r"\b", normalized)
    }


def check_content_preservation(before: AnalysisResult, after: AnalysisResult) -> dict[str, Any]:
    """检查简化改写是否保留核心信息、逻辑关系与关键数据。

    Args:
        before: 原文分析结果。
        after: 调整后文本分析结果。

    Returns:
        含实词保留率、词汇重叠度、逻辑连接词与数字保留情况、风险提示的字典。
    """
    old_content = _content_lemmas(before)
    new_content = _content_lemmas(after)
    overlap = old_content & new_content
    missing_content = sorted(old_content - new_content)
    retention = round(100.0 * len(overlap) / len(old_content), 1) if old_content else 100.0
    jaccard = round(100.0 * len(overlap) / len(old_content | new_content), 1) if (old_content | new_content) else 100.0

    old_markers = _found_markers(before.text)
    new_markers = _found_markers(after.text)
    kept_markers = old_markers & new_markers
    marker_retention = round(100.0 * len(kept_markers) / len(old_markers), 1) if old_markers else 100.0

    old_numbers = set(NUMBER_RE.findall(before.text))
    new_numbers = set(NUMBER_RE.findall(after.text))
    kept_numbers = old_numbers & new_numbers
    number_retention = round(100.0 * len(kept_numbers) / len(old_numbers), 1) if old_numbers else 100.0

    word_ratio = round(100.0 * after.word_count / max(1, before.word_count), 1)
    warnings: list[str] = []
    if retention < 70.0:
        warnings.append(
            f"过度删减风险：原文 {len(old_content)} 个核心实词仅按原形匹配到 {len(overlap)} 个（{retention:.1f}%），"
            "建议核对是否保留主要人物、事物、动作与观点词（同义替换可能未匹配，需人工确认）。"
        )
    if marker_retention < 60.0 and old_markers:
        missing = "、".join(sorted(old_markers - new_markers))
        warnings.append(
            f"逻辑关系缺失风险：原文逻辑连接词仅保留 {marker_retention:.1f}%，遗漏 {missing}；"
            "简化时建议保留转折、因果、时序等连接信号。"
        )
    if number_retention < 80.0 and old_numbers:
        missing_nums = "、".join(sorted(old_numbers - new_numbers))
        warnings.append(f"关键信息丢失风险：原文数字/数据 {missing_nums} 未出现在调整后文本中。")
    if word_ratio < 60.0:
        warnings.append(
            f"篇幅大幅缩短：调整后词数为原文的 {word_ratio:.1f}%，请核对是否误删段落或支撑细节。"
        )

    formulas = {
        "content_word_retention": (
            "核心实词保留率 = 调整后文本仍按原形匹配到的原文核心实词数 ÷ 原文核心实词总数 × 100%"
            "（核心实词：名词/动词/形容词/副词/数词的原形，排除功能词与长度≤2 的词）"
        ),
        "marker_retention": "逻辑连接词保留率 = 仍出现在调整后文本中的原文逻辑连接词种数 ÷ 原文逻辑连接词种数 × 100%",
        "number_retention": "数字/关键信息保留率 = 仍出现在调整后文本中的原文数字（含百分数）种数 ÷ 原文数字种数 × 100%",
        "word_count_ratio": "调整后词数占比 = 调整后文本总词数 ÷ 原文总词数 × 100%",
    }
    return {
        "content_word_retention": retention,
        "content_word_overlap_jaccard": jaccard,
        "original_content_words": len(old_content),
        "retained_content_words": len(overlap),
        "missing_content_words": missing_content,
        "marker_retention": marker_retention,
        "original_markers": sorted(old_markers),
        "retained_markers": sorted(kept_markers),
        "missing_markers": sorted(old_markers - new_markers),
        "number_retention": number_retention,
        "original_numbers": sorted(old_numbers),
        "missing_numbers": sorted(old_numbers - new_numbers),
        "word_count_ratio": word_ratio,
        "formulas": formulas,
        # 词汇未匹配不等于语义信息丢失：本核验只做字面匹配，必须由人工确认语义
        "needs_manual_review": True,
        "review_note": (
            "本核验仅基于字面（原形）匹配：同义替换、改述、合并表述或词性转换都可能造成未匹配，"
            "因此词汇未匹配不等于语义信息丢失，也不能仅凭匹配率断言原文信息已被删除或没有删减风险。"
            "请人工核查原文主要观点、核心事实、逻辑连接关系与关键数据是否在调整后文本中得到保留。"
        ),
        "warnings": warnings,
    }


@dataclass
class ComparisonResult:
    """原文与调整后文本的结构化对照结果。"""

    target_level: str
    before_label: str
    after_label: str
    progress_status: str
    progress_label: str
    before_coverage: float
    after_coverage: float
    coverage_pp_delta: float
    metric_rows: list[dict[str, str]] = field(default_factory=list)
    improvements: list[str] = field(default_factory=list)
    regressions: list[str] = field(default_factory=list)
    remaining_issues: list[str] = field(default_factory=list)
    advisories: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    content_preservation: dict[str, Any] = field(default_factory=dict)
    rules_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        """转为可序列化字典。"""
        return {
            "target_level": self.target_level,
            "before_label": self.before_label,
            "after_label": self.after_label,
            "progress_status": self.progress_status,
            "progress_label": self.progress_label,
            "before_coverage": self.before_coverage,
            "after_coverage": self.after_coverage,
            "coverage_pp_delta": self.coverage_pp_delta,
            "metric_rows": self.metric_rows,
            "improvements": self.improvements,
            "regressions": self.regressions,
            "remaining_issues": self.remaining_issues,
            "advisories": self.advisories,
            "next_steps": self.next_steps,
            "content_preservation": self.content_preservation,
            "rules_note": self.rules_note,
        }


def _pct(value: float) -> float:
    """将 0–1 的比率转为百分比数值。"""
    return round(value * 100.0, 2)


def _row(label: str, before: str, after: str, change: str, note: str) -> dict[str, str]:
    """构造对比表的一行。"""
    return {"指标": label, "原文": before, "调整后文本": after, "变化": change, "判断依据/参考线": note}


def compare_adaptations(
    before_result: AnalysisResult,
    before_selection: AnnotationSelection,
    before_fit: AdaptationReport,
    after_result: AnalysisResult,
    after_selection: AnnotationSelection,
    after_fit: AdaptationReport,
) -> ComparisonResult:
    """按完全相同的规则与目标水平对比原文和调整后文本。

    Args:
        before_result: 原文分析结果（来自「文本分析」页）。
        before_selection: 原文目标水平词汇选择。
        before_fit: 原文适配报告。
        after_result: 调整后文本重新分析的结果。
        after_selection: 调整后文本目标水平词汇选择。
        after_fit: 调整后文本适配报告。

    Returns:
        ComparisonResult，含百分点变化、改善项、剩余问题及内容保留度。

    Raises:
        ValueError: 若前后目标水平不一致，拒绝比较以保证数据可比。
    """
    target = before_fit.target_level
    if not (after_fit.target_level == target == before_selection.target_level == after_selection.target_level):
        raise ValueError("前后评估的目标英语水平不一致，不能进行对比")

    b_cov = exact_coverage(before_result, target)
    a_cov = exact_coverage(after_result, target)
    b_over_ratio = _pct(before_fit.over_level_ratio)
    a_over_ratio = _pct(after_fit.over_level_ratio)
    b_complex = _pct(before_result.syntax["complex_sentence_ratio"])
    a_complex = _pct(after_result.syntax["complex_sentence_ratio"])
    b_asl = before_result.basic["avg_sentence_length"]
    a_asl = after_result.basic["avg_sentence_length"]
    b_tunit = before_result.syntax["avg_tunit_length"]
    a_tunit = after_result.syntax["avg_tunit_length"]
    b_sub_ratio = _pct(before_result.syntax["subordinate_clause_ratio"])
    a_sub_ratio = _pct(after_result.syntax["subordinate_clause_ratio"])

    b_est = before_result.cefr_estimate["level"]
    a_est = after_result.cefr_estimate["level"]
    est_delta = CEFR_INDEX[a_est] - CEFR_INDEX[b_est]
    est_change = "不变" if est_delta == 0 else (f"降低 {abs(est_delta)} 个等级" if est_delta < 0 else f"升高 {est_delta} 个等级")

    rows = [
        _row("目标等级及以下覆盖率", format_percent(b_cov), format_percent(a_cov),
             format_pp_delta(b_cov, a_cov),
             f"独立阅读 ≥{COVERAGE_INDEPENDENT:.0f}%；配合注释 ≥{COVERAGE_WITH_GLOSSARY:.0f}%"),
        _row("超纲词占比", format_percent(b_over_ratio), format_percent(a_over_ratio),
             format_pp_delta(b_over_ratio, a_over_ratio),
             f"独立阅读 ≤{OVER_RATIO_INDEPENDENT * 100:.0f}%；配合注释 ≤{OVER_RATIO_WITH_GLOSSARY * 100:.0f}%"),
        _row("复杂句比例", format_percent(b_complex), format_percent(a_complex),
             format_pp_delta(b_complex, a_complex),
             f"建议 ≤{COMPLEX_RATIO_INDEPENDENT * 100:.0f}%"),
        _row("超纲词种数", str(before_fit.over_level_types), str(after_fit.over_level_types),
             f"{after_fit.over_level_types - before_fit.over_level_types:+d} 种",
             "按原形词去重，词形变化合并计数"),
        _row("超纲词出现次数", str(before_fit.over_level_tokens), str(after_fit.over_level_tokens),
             f"{after_fit.over_level_tokens - before_fit.over_level_tokens:+d} 词次",
             "按全部词次计"),
        _row("平均句长", f"{b_asl:.2f} 词", f"{a_asl:.2f} 词", f"{a_asl - b_asl:+.2f} 词",
             "总词数 / 总句数"),
        _row("T-unit 平均长度（近似）", f"{b_tunit:.2f} 词", f"{a_tunit:.2f} 词", f"{a_tunit - b_tunit:+.2f} 词",
             "总词数 / T-unit 数（每句 1 个 + 并列连词引导的独立分句，规则近似）"),
        _row("从句比例", format_percent(b_sub_ratio), format_percent(a_sub_ratio),
             format_pp_delta(b_sub_ratio, a_sub_ratio),
             "从句数 / 全部分句数（T-unit + 从句，规则近似）"),
        _row("长句数（>25词）", str(before_result.syntax["long_sentence_count"]),
             str(after_result.syntax["long_sentence_count"]),
             f"{after_result.syntax['long_sentence_count'] - before_result.syntax['long_sentence_count']:+d} 句",
             "长句建议拆分但不删减信息"),
        _row("全文估计难度（辅助）", b_est, a_est, est_change,
             "多指标加权近似估计，非官方 CEFR 测评"),
        _row("文本规模", f"{before_result.word_count} 词 / {len(before_result.sentences)} 句",
             f"{after_result.word_count} 词 / {len(after_result.sentences)} 句",
             f"{after_result.word_count - before_result.word_count:+d} 词",
             "用于核查是否过度删减"),
    ]

    improvements: list[str] = []
    regressions: list[str] = []
    if a_cov > b_cov:
        improvements.append(f"目标等级及以下覆盖率由 {b_cov:.2f}% 提高到 {a_cov:.2f}%（{format_pp_delta(b_cov, a_cov)}）。")
    elif a_cov < b_cov:
        regressions.append(f"目标等级及以下覆盖率由 {b_cov:.2f}% 降至 {a_cov:.2f}%（{format_pp_delta(b_cov, a_cov)}）。")
    if a_over_ratio < b_over_ratio:
        improvements.append(f"超纲词占比由 {b_over_ratio:.2f}% 降至 {a_over_ratio:.2f}%（{format_pp_delta(b_over_ratio, a_over_ratio)}）。")
    elif a_over_ratio > b_over_ratio:
        regressions.append(f"超纲词占比由 {b_over_ratio:.2f}% 升至 {a_over_ratio:.2f}%（{format_pp_delta(b_over_ratio, a_over_ratio)}）。")
    if after_fit.over_level_types < before_fit.over_level_types:
        improvements.append(f"超纲词种数由 {before_fit.over_level_types} 种减少到 {after_fit.over_level_types} 种。")
    elif after_fit.over_level_types > before_fit.over_level_types:
        regressions.append(f"超纲词种数由 {before_fit.over_level_types} 种增加到 {after_fit.over_level_types} 种。")
    if a_complex < b_complex:
        improvements.append(f"复杂句比例由 {b_complex:.2f}% 降至 {a_complex:.2f}%（{format_pp_delta(b_complex, a_complex)}）。")
    elif a_complex > b_complex:
        regressions.append(f"复杂句比例由 {b_complex:.2f}% 升至 {a_complex:.2f}%（{format_pp_delta(b_complex, a_complex)}）。")
    if a_asl < b_asl:
        improvements.append(f"平均句长由 {b_asl:.2f} 词缩短到 {a_asl:.2f} 词（{a_asl - b_asl:+.2f} 词）。")
    elif a_asl > b_asl:
        regressions.append(f"平均句长由 {b_asl:.2f} 词增加到 {a_asl:.2f} 词（{a_asl - b_asl:+.2f} 词）。")
    if est_delta < 0:
        improvements.append(f"全文估计难度由 {b_est} 降至 {a_est}（辅助估计）。")
    elif est_delta > 0:
        regressions.append(f"全文估计难度由 {b_est} 升至 {a_est}（辅助估计）。")

    remaining_issues: list[str] = []
    if a_cov < COVERAGE_INDEPENDENT:
        gap = COVERAGE_INDEPENDENT - a_cov
        glossary_part = ("已达到配合注释参考线" if a_cov >= COVERAGE_WITH_GLOSSARY
                         else f"距离配合注释参考线 {COVERAGE_WITH_GLOSSARY:.0f}% 仍差 {COVERAGE_WITH_GLOSSARY - a_cov:.2f} 个百分点")
        remaining_issues.append(
            f"覆盖率 {a_cov:.2f}%，仍低于独立阅读 95% 参考线 {gap:.2f} 个百分点；{glossary_part}。"
        )
    if a_over_ratio > OVER_RATIO_INDEPENDENT * 100:
        remaining_issues.append(
            f"超纲词占比 {a_over_ratio:.2f}%，仍高于独立阅读 ≤5% 参考线 "
            f"{a_over_ratio - OVER_RATIO_INDEPENDENT * 100:.2f} 个百分点"
            f"（配合注释 ≤{OVER_RATIO_WITH_GLOSSARY * 100:.0f}%：{'达到' if a_over_ratio <= OVER_RATIO_WITH_GLOSSARY * 100 else '未达到'}）。"
        )
    if a_complex > COMPLEX_RATIO_INDEPENDENT * 100:
        remaining_issues.append(
            f"复杂句比例 {a_complex:.2f}%，仍高于 ≤{COMPLEX_RATIO_INDEPENDENT * 100:.0f}% 参考线 "
            f"{a_complex - COMPLEX_RATIO_INDEPENDENT * 100:.2f} 个百分点。"
        )
    # 全文估计难度是辅助估计，只作补充提示，不单独作为「未达标」的判定依据，
    # 以保证与适配分析的三项参考线口径一致（适配结论按同一组阈值判定）。
    advisories: list[str] = []
    if CEFR_INDEX[a_est] > CEFR_INDEX[target]:
        advisories.append(
            f"补充提示（不计入达标判定）：全文估计难度 {a_est} 仍高于目标水平 {target} "
            f"{CEFR_INDEX[a_est] - CEFR_INDEX[target]} 个等级；该等级为多指标加权近似估计，非官方 CEFR 测评，仅供参考。"
        )

    independent_ok = not remaining_issues
    glossary_ok = (a_cov >= COVERAGE_WITH_GLOSSARY and a_over_ratio <= OVER_RATIO_WITH_GLOSSARY * 100)
    improved = bool(improvements) and not regressions
    if independent_ok:
        status = "达标"
        progress_label = "调整后达到推荐标准（适合该水平学生独立阅读）"
    elif glossary_ok and improved:
        status = "改善但未达独立阅读标准"
        progress_label = "调整后达到「配合词汇注释使用」标准，但独立阅读仍有剩余问题"
    elif improvements and regressions:
        status = "改善与下降并存"
        progress_label = "调整后部分指标改善、部分指标下降，建议逐项检查改写"
    elif improved:
        status = "改善但未达标"
        progress_label = "调整后有改善，但仍未达到推荐标准"
    elif regressions:
        status = "指标下降"
        progress_label = "调整后出现指标下降，建议检查改写方向"
    else:
        status = "无变化"
        progress_label = "调整后各项指标未见明显改善"

    preservation = check_content_preservation(before_result, after_result)
    next_steps: list[str] = []
    if after_selection.over_level:
        top = sorted(after_selection.over_level, key=lambda i: (-i.count, -i.level_num))[:6]
        words = "、".join(f"{i.lemma}（{i.level}，{i.count}次）" for i in top)
        next_steps.append(f"针对调整后仍超纲的高频词继续替换或加注：{words}。")
    if after_fit.difficult_sentences:
        top_sent = after_fit.difficult_sentences[0]
        next_steps.append(
            f"第 {top_sent.index} 句仍有 {top_sent.word_count} 词、{len(top_sent.markers)} 处从句标记、"
            f"{top_sent.over_level_count} 个超纲词，可拆分为两句并保留全部要点。"
        )
    if not next_steps:
        next_steps.append("当前指标已达标，可结合学生实际词汇量复核后用于教学。")
    if preservation["missing_content_words"]:
        shown = "、".join(preservation["missing_content_words"][:12])
        ellipsis = " 等" if len(preservation["missing_content_words"]) > 12 else ""
        next_steps.append(
            f"人工核查未按原形匹配到的核心实词：{shown}{ellipsis}；确认是已用同义词/改述保留，还是确有信息删减。"
        )
    next_steps.extend(preservation["warnings"])

    rules_note = (
        f"前后两次评估使用完全相同目标水平 {target}、同一本地词库实例与同一 analyze_text / "
        "select_vocabulary / analyze_fit 规则；覆盖率按全部词次计算，未知/待确认词计入未覆盖，"
        "百分比变化以「个百分点」表示，不做不同口径换算；内容保留度只做字面匹配，不代表语义判断。"
    )

    return ComparisonResult(
        target_level=target,
        before_label=before_fit.label,
        after_label=after_fit.label,
        progress_status=status,
        progress_label=progress_label,
        before_coverage=b_cov,
        after_coverage=a_cov,
        coverage_pp_delta=round(a_cov - b_cov, 2),
        metric_rows=rows,
        improvements=improvements,
        regressions=regressions,
        remaining_issues=remaining_issues,
        advisories=advisories,
        next_steps=next_steps,
        content_preservation=preservation,
        rules_note=rules_note,
    )
