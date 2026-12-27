"""第四阶段测试：目标水平适配分析与 Word 注释版导出。"""

from __future__ import annotations

import io
import os
import sys
import unittest

from docx import Document
from docx.enum.text import WD_COLOR_INDEX

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from englishread.adaptation import analyze_fit  # noqa: E402
from englishread.analyzer import analyze_text  # noqa: E402
from englishread.annotator import select_vocabulary  # noqa: E402
from englishread.exporter import export_annotated_docx, iter_segments  # noqa: E402
from englishread.lexicon import get_lexicon  # noqa: E402


def _sample(name: str) -> str:
    with open(os.path.join(ROOT, "samples", name), encoding="utf-8") as f:
        return f.read()


class TestStage4(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lex = get_lexicon()
        cls.results = {
            name: analyze_text(_sample(fname), cls.lex)
            for name, fname in [
                ("A1", "01_a1_my_morning.txt"),
                ("B1", "02_b1_school_trip.txt"),
                ("C2", "03_c2_digital_memory.txt"),
            ]
        }

    def test_fit_a1_text_for_a1(self) -> None:
        r = self.results["A1"]
        sel = select_vocabulary(r, "A1")
        fit = analyze_fit(r, sel)
        self.assertTrue(fit.suitable)
        self.assertGreaterEqual(fit.coverage, 95)
        self.assertFalse(fit.needs_glossary)
        self.assertTrue(any("95%" in reason for reason in fit.reasons))
        self.assertTrue(fit.suggestions)

    def test_fit_b1_text_for_a1(self) -> None:
        r = self.results["B1"]
        sel = select_vocabulary(r, "A1")
        fit = analyze_fit(r, sel)
        self.assertFalse(fit.suitable)
        self.assertTrue(fit.needs_glossary)
        self.assertLess(fit.coverage, 95)
        self.assertGreater(fit.over_level_types, 0)
        self.assertTrue(fit.difficult_sentences)
        self.assertTrue(any("优先预教" in s for s in fit.suggestions))

    def test_fit_c2_text_for_b1(self) -> None:
        r = self.results["C2"]
        sel = select_vocabulary(r, "B1")
        fit = analyze_fit(r, sel)
        self.assertFalse(fit.suitable)
        self.assertLess(fit.coverage, 88)
        self.assertGreater(fit.over_level_ratio, 0.12)

    def test_fit_label_reason_matches_blocking_metric(self) -> None:
        """「基本适合」需说明受哪项指标限制：缺词汇注释、复杂句偏多或两者兼有。"""
        r = self.results["C2"]
        fit_c2 = analyze_fit(r, select_vocabulary(r, "C2"))
        self.assertTrue(fit_c2.suitable)
        self.assertLessEqual(fit_c2.over_level_ratio, 0.05)
        self.assertGreater(r.syntax["complex_sentence_ratio"], 0.35)
        self.assertIn("复杂句偏多", fit_c2.label)
        self.assertNotIn("词汇注释", fit_c2.label)
        fit_c1 = analyze_fit(r, select_vocabulary(r, "C1"))
        self.assertIn("词汇注释与长难句讲解", fit_c1.label)
        b1 = self.results["B1"]
        self.assertEqual(analyze_fit(b1, select_vocabulary(b1, "B1")).label, "适合该水平学生独立阅读")
        self.assertEqual(analyze_fit(b1, select_vocabulary(b1, "A2")).label, "基本适合，建议配合词汇注释使用")

    def test_fit_unknown_only_text_gives_clean_suggestion(self) -> None:
        """覆盖率因未收录词偏低时，教学建议应指向待确认词而不是拼出空的超纲词清单。"""
        text = "The zzzqxwxyzs blorptasticized frimblewooks snarkled wugmuffins and the quibbleflops gronked the flimflammed zorks."
        r = analyze_text(text, self.lex)
        sel = select_vocabulary(r, "A1")
        fit = analyze_fit(r, sel)
        self.assertFalse(sel.over_level)
        self.assertGreater(len(sel.unknown), 0)
        self.assertLess(fit.coverage, 88)
        joined = " ".join(fit.suggestions)
        self.assertIn("未收录", joined)
        self.assertNotIn("：。", joined)
        self.assertTrue(any("T-unit" in reason for reason in fit.reasons))
        self.assertEqual(fit.to_dict()["coverage_exact"], round(fit.coverage_exact, 2))

    def test_segments_cover_text(self) -> None:
        r = self.results["B1"]
        sel = select_vocabulary(r, "A1")
        segments = list(iter_segments(r.text, sel))
        self.assertEqual("".join(r.text[s:e] for _, s, e, _ in segments), r.text)
        self.assertEqual(segments[0][0], "plain")

    def test_docx_export(self) -> None:
        r = self.results["B1"]
        sel = select_vocabulary(r, "A1")
        fit = analyze_fit(r, sel)
        data = export_annotated_docx(r, sel, fit)
        self.assertGreater(len(data), 10000)
        doc = Document(io.BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("EnglishRead 注释版阅读材料", text)
        self.assertIn("一、原文（高亮注释版）", text)
        self.assertIn("二、生词表", text)
        self.assertTrue(any(run.font.highlight_color == WD_COLOR_INDEX.YELLOW for p in doc.paragraphs for run in p.runs))
        self.assertEqual(len(doc.tables), 1)
        self.assertEqual(len(doc.tables[0].rows), len(sel.over_level) + 1)
        self.assertEqual(doc.tables[0].rows[0].cells[0].text, "编号")
        self.assertIn(sel.over_level[0].lemma, doc.tables[0].rows[1].cells[1].text)

    def test_docx_unknown_section(self) -> None:
        text = "The zzzqxwxyz and blorptastic device were displayed in the museum."
        r = analyze_text(text, self.lex)
        sel = select_vocabulary(r, "B2")
        fit = analyze_fit(r, sel)
        self.assertGreater(len(sel.unknown), 0)
        data = export_annotated_docx(r, sel, fit)
        doc = Document(io.BytesIO(data))
        self.assertTrue(any("待确认词汇" in p.text for p in doc.paragraphs))
        unknown_table = doc.tables[-1]
        unknown_words = {row.cells[0].text for row in unknown_table.rows[1:]}
        self.assertIn("zzzqxwxyz", unknown_words)
        self.assertTrue(any(run.font.highlight_color == WD_COLOR_INDEX.GRAY_25 for p in doc.paragraphs for run in p.runs))


if __name__ == "__main__":
    unittest.main(verbosity=2)
