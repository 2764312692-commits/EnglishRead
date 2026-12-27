"""调整前后对比测试：同口径、百分点展示、剩余问题与内容保留度。"""

from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from englishread.adaptation import analyze_fit  # noqa: E402
from englishread.analyzer import analyze_text  # noqa: E402
from englishread.annotator import select_vocabulary  # noqa: E402
from englishread.comparison import (  # noqa: E402
    check_content_preservation,
    compare_adaptations,
    exact_coverage,
    format_pp_delta,
)
from englishread.lexicon import get_lexicon  # noqa: E402


def _load(name: str) -> str:
    with open(os.path.join(ROOT, "samples", name), encoding="utf-8") as f:
        return f.read()


class TestComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lex = get_lexicon()
        cls.before_text = _load("02_b1_school_trip.txt")
        cls.after_text = _load("02_b1_school_trip_adjusted.txt")

    def _compare(self, target: str, after_text: str | None = None):
        r1 = analyze_text(self.before_text, self.lex)
        r2 = analyze_text(after_text or self.after_text, self.lex)
        s1 = select_vocabulary(r1, target)
        s2 = select_vocabulary(r2, target)
        f1 = analyze_fit(r1, s1)
        f2 = analyze_fit(r2, s2)
        return compare_adaptations(r1, s1, f1, r2, s2, f2), r1, r2, f1, f2

    def test_percentage_point_formatting(self) -> None:
        self.assertEqual(format_pp_delta(75.20, 82.39), "+7.19 个百分点")
        self.assertEqual(format_pp_delta(30.00, 27.70), "-2.30 个百分点")
        self.assertEqual(format_pp_delta(50.0, 50.0), "0.00 个百分点")

    def test_same_target_level_is_enforced(self) -> None:
        r1 = analyze_text(self.before_text, self.lex)
        r2 = analyze_text(self.after_text, self.lex)
        f1 = analyze_fit(r1, select_vocabulary(r1, "A1"))
        f2 = analyze_fit(r2, select_vocabulary(r2, "A2"))
        with self.assertRaises(ValueError):
            compare_adaptations(r1, select_vocabulary(r1, "A1"), f1,
                                r2, select_vocabulary(r2, "A2"), f2)

    def test_improved_but_still_below_recommended(self) -> None:
        comp, _, _, f1, f2 = self._compare("A1")
        self.assertEqual(f1.label, f2.label)
        self.assertEqual(comp.progress_status, "改善但未达标")
        self.assertIn("仍", comp.progress_label)
        self.assertNotEqual(comp.progress_label, comp.after_label)
        self.assertTrue(comp.remaining_issues)
        joined = " ".join(comp.remaining_issues)
        self.assertIn("95%", joined)
        self.assertIn("个百分点", joined)
        self.assertTrue(comp.improvements)
        cov_row = comp.metric_rows[0]
        self.assertIn("个百分点", cov_row["变化"])
        self.assertTrue(cov_row["变化"].startswith("+"))
        self.assertIn("完全相同目标水平 A1", comp.rules_note)

    def test_reaches_recommended_standard(self) -> None:
        comp, _, _, _, _ = self._compare("A2")
        self.assertEqual(comp.progress_status, "达标")
        self.assertFalse(comp.remaining_issues)
        self.assertIn("达到推荐标准", comp.progress_label)

    def test_content_preservation_and_over_deletion_warning(self) -> None:
        comp, r1, r2, _, _ = self._compare("A1")
        p = comp.content_preservation
        self.assertGreaterEqual(p["content_word_retention"], 70.0)
        self.assertEqual(p["marker_retention"], 100.0)
        self.assertEqual(p["number_retention"], 100.0)
        self.assertFalse(p["warnings"])
        self.assertEqual(check_content_preservation(r1, r2), p)

        truncated = "Our class visited the science museum."
        comp_short, _, _, _, _ = self._compare("A1", truncated)
        p_short = comp_short.content_preservation
        self.assertLess(p_short["content_word_retention"], 70.0)
        self.assertTrue(p_short["warnings"])
        self.assertTrue(any("过度删减" in w for w in p_short["warnings"]))

    def test_exact_coverage_matches_token_count(self) -> None:
        r1 = analyze_text(self.before_text, self.lex)
        cov = exact_coverage(r1, "A1")
        manual = 100.0 * sum(
            1 for t in r1.tokens if t.level_num is not None and t.level_num <= 1
        ) / r1.word_count
        self.assertAlmostEqual(cov, round(manual, 2), places=2)

    def test_content_preservation_exposes_method_and_missing_words(self) -> None:
        """保留率需给出计算方式、未匹配核心实词，并明确需人工核查语义。"""
        comp, _, _, _, _ = self._compare("A1")
        p = comp.content_preservation
        self.assertTrue(p["needs_manual_review"])
        self.assertIn("不等于语义信息丢失", p["review_note"])
        self.assertEqual(set(p["formulas"]), {
            "content_word_retention", "marker_retention", "number_retention", "word_count_ratio",
        })
        self.assertIn("核心实词保留率 =", p["formulas"]["content_word_retention"])
        self.assertEqual(
            p["retained_content_words"] + len(p["missing_content_words"]),
            p["original_content_words"],
        )
        # 改写样例把 examine 换成 look at、exhibition 换成 show，按原形不会匹配到
        self.assertIn("examine", p["missing_content_words"])
        self.assertIn("exhibition", p["missing_content_words"])
        self.assertTrue(any("examine" in step for step in comp.next_steps))
        self.assertTrue(p["warnings"] or p["content_word_retention"] >= 70.0)

    def test_tunit_rows_in_comparison_table(self) -> None:
        comp, r1, r2, _, _ = self._compare("A1")
        labels = [row["指标"] for row in comp.metric_rows]
        self.assertIn("T-unit 平均长度（近似）", labels)
        self.assertIn("从句比例", labels)
        row = comp.metric_rows[labels.index("T-unit 平均长度（近似）")]
        self.assertEqual(row["原文"], f"{r1.syntax['avg_tunit_length']:.2f} 词")
        self.assertEqual(row["调整后文本"], f"{r2.syntax['avg_tunit_length']:.2f} 词")

    def test_cefr_advisory_does_not_block_pass(self) -> None:
        """全文估计难度只是辅助提示：三项参考线均达标时应判为达标，并单列补充提示。"""
        text = (
            "I get up at seven every morning and I eat bread and I drink milk and I go to school with my friend "
            "and we talk about our class and we play games in the big yard. "
            "My friend and I do our homework in the kitchen because my mother likes to help us and then we watch a film "
            "about animals and we go to bed early at night. "
            "On Saturday my family goes to the park and we take a ball and we run and we jump and we eat a big lunch "
            "near the lake and we look at the birds. "
            "On Sunday I help my mother at home and I clean my room and I read a good book and I write in my diary "
            "and I go to bed at nine."
        )
        r = analyze_text(text, self.lex)
        sel = select_vocabulary(r, "A2")
        fit = analyze_fit(r, sel)
        self.assertTrue(fit.suitable)
        comp = compare_adaptations(r, sel, fit, r, sel, fit)
        self.assertEqual(r.cefr_estimate["level"], "B1")
        self.assertEqual(comp.progress_status, "达标")
        self.assertFalse(comp.remaining_issues)
        self.assertEqual(len(comp.advisories), 1)
        self.assertIn("不计入达标判定", comp.advisories[0])
        self.assertIn("advisories", comp.to_dict())

    def test_mixed_improvement_and_regression_status(self) -> None:
        """覆盖率改善但句长/复杂句变差时，不应给出单边乐观或仅『指标下降』的结论。"""
        paras = [p.strip() for p in self.after_text.split("\n\n") if p.strip()]
        merged = paras[0] + "\n\n" + " ".join(paras[1:]).replace(". ", ", and ")
        comp, _, _, _, _ = self._compare("A1", merged)
        self.assertTrue(comp.improvements)
        self.assertTrue(comp.regressions)
        self.assertFalse(comp.remaining_issues == [])
        self.assertEqual(comp.progress_status, "改善与下降并存")
        self.assertIn("部分指标改善", comp.progress_label)
        self.assertNotIn("达到推荐标准", comp.progress_label)


if __name__ == "__main__":
    unittest.main(verbosity=2)
