"""第三阶段测试：超目标词汇识别、高亮与词汇查询数据。"""

from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from englishread.analyzer import analyze_text  # noqa: E402
from englishread.annotator import render_highlighted_html, select_vocabulary  # noqa: E402
from englishread.lexicon import get_lexicon  # noqa: E402

SAMPLE_B1 = os.path.join(ROOT, "samples", "02_b1_school_trip.txt")
SAMPLE_C2 = os.path.join(ROOT, "samples", "03_c2_digital_memory.txt")


class TestStage3(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lex = get_lexicon()

    def test_select_over_level(self) -> None:
        with open(SAMPLE_B1, encoding="utf-8") as f:
            text = f.read()
        result = analyze_text(text, self.lex)
        sel = select_vocabulary(result, "A1")
        self.assertGreater(len(sel.over_level), 5)
        self.assertGreaterEqual(sel.over_level_token_count, len(sel.over_level))
        self.assertTrue(all(item.level_num > 1 for item in sel.over_level))
        self.assertEqual([item.number for item in sel.over_level], list(range(1, len(sel.over_level) + 1)))
        # 目标设为 C2 时，超纲词应大幅减少
        sel_c2 = select_vocabulary(result, "C2")
        self.assertLess(len(sel_c2.over_level), len(sel.over_level))

    def test_same_lemma_consistent_annotation(self) -> None:
        text = "The children were playing. One child ran home, and other children followed."
        result = analyze_text(text, self.lex)
        sel = select_vocabulary(result, "B2")
        # 若 child 超出目标，则多种词形应合并为同一词条
        by_lemma = {item.lemma: item for item in sel.over_level}
        if "child" in by_lemma:
            self.assertEqual(by_lemma["child"].count, 3)
            self.assertEqual(len(by_lemma["child"].occurrences), 3)

    def test_unknown_words_marked_separately(self) -> None:
        text = "The zzzqxwxyz met a blorptastic creature near Tom's house."
        result = analyze_text(text, self.lex)
        sel = select_vocabulary(result, "A2")
        unknown_lemmas = {item.lemma for item in sel.unknown}
        self.assertIn("zzzqxwxyz", unknown_lemmas)
        self.assertIn("blorptastic", unknown_lemmas)
        self.assertNotIn("tom", unknown_lemmas)
        self.assertNotIn("zzzqxwxyz", sel.lemma_to_item)

    def test_dictionary_fields(self) -> None:
        result = analyze_text("Nevertheless, the ephemeral archive disappeared.", self.lex)
        sel = select_vocabulary(result, "B2")
        item = sel.lemma_to_item.get("nevertheless") or sel.lemma_to_item.get("ephemeral")
        self.assertIsNotNone(item)
        self.assertTrue(item.phonetic)
        self.assertTrue(item.zh)
        self.assertTrue(item.en_def or item.example)

    def test_highlight_html_and_escaping(self) -> None:
        text = "The ephemeral zzzqxwxyz <script>alert(1)</script> archive disappeared. However, it was preserved."
        result = analyze_text(text, self.lex)
        sel = select_vocabulary(result, "B1")
        highlighted = render_highlighted_html(text, sel, selected_lemma="ephemeral")
        self.assertIn("data-lemma=", highlighted)
        self.assertIn("&lt;script&gt;", highlighted)
        self.assertNotIn("<script>", highlighted)
        self.assertIn("er-selected", highlighted)
        self.assertIn("er-unknown", highlighted)

    def test_component_exists(self) -> None:
        path = os.path.join(ROOT, "englishread", "components", "highlight_reader", "index.html")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as f:
            content = f.read()
        self.assertIn("streamlit:setComponentValue", content)
        self.assertIn("streamlit:componentReady", content)


if __name__ == "__main__":
    unittest.main(verbosity=2)
