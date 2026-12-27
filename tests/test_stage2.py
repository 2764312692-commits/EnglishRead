"""第二阶段测试：词汇等级、词形还原、句法复杂度与 CEFR 近似评估。"""

from __future__ import annotations

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from englishread.analyzer import CEFR_ORDER, analyze_text, count_syllables  # noqa: E402
from englishread.lexicon import get_lexicon  # noqa: E402

SAMPLES = {
    "A1": os.path.join(ROOT, "samples", "01_a1_my_morning.txt"),
    "B1": os.path.join(ROOT, "samples", "02_b1_school_trip.txt"),
    "C2": os.path.join(ROOT, "samples", "03_c2_digital_memory.txt"),
}


def _load(name: str) -> str:
    with open(SAMPLES[name], encoding="utf-8") as f:
        return f.read()


class TestStage2(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.lex = get_lexicon()

    def test_lexicon_loaded(self) -> None:
        stats = self.lex.stats()
        self.assertGreater(stats["lemma_words"], 30000)
        self.assertGreater(stats["dictionary_words"], 30000)
        self.assertGreater(stats["inflection_rules"], 50000)

    def test_lemmatization(self) -> None:
        cases = {
            "children": "child", "walked": "walk", "running": "run",
            "happier": "happy", "were": "be", "better": "good", "museums": "museum",
        }
        for surface, expected in cases.items():
            self.assertEqual(self.lex.lemmatize(surface), expected, surface)

    def test_unknown_words_not_labeled_high_level(self) -> None:
        text = "The zzzqxwxyz and qwertyuiop are very blorptastic in this text."
        result = analyze_text(text, self.lex)
        unknown_tokens = [t for t in result.tokens if not t.known]
        self.assertEqual(len(unknown_tokens), 3)
        self.assertTrue(all(t.level is None for t in unknown_tokens))
        self.assertGreater(result.vocabulary["unknown_count"], 0)

    def test_level_distribution_matches_word_count(self) -> None:
        for name in SAMPLES:
            result = analyze_text(_load(name), self.lex)
            dist_sum = sum(result.vocabulary["level_distribution"].values())
            self.assertEqual(dist_sum + result.vocabulary["unknown_count"], result.word_count, name)

    def test_coverage_monotonic(self) -> None:
        result = analyze_text(_load("B1"), self.lex)
        cov = [result.vocabulary["coverage_by_level"][lvl] for lvl in CEFR_ORDER]
        self.assertEqual(cov, sorted(cov))

    def test_repeated_inflections_share_lemma(self) -> None:
        result = analyze_text("The children were running, and one child ran faster.", self.lex)
        lemmas = {t.lemma for t in result.tokens if t.lemma in {"child", "run", "be"}}
        self.assertEqual(lemmas, {"child", "run", "be"})
        child_tokens = [t for t in result.tokens if t.lemma == "child"]
        self.assertEqual(len(child_tokens), 2)
        self.assertTrue(all(t.level == "A1" for t in child_tokens))

    def test_syntax_and_readability(self) -> None:
        result = analyze_text(_load("B1"), self.lex)
        self.assertGreater(result.syntax["subordinate_clause_count"], 0)
        self.assertGreater(result.syntax["complex_sentence_ratio"], 0)
        self.assertGreater(result.syntax["passive_voice_count"], 0)
        self.assertTrue(all(math.isfinite(v) for v in result.readability.values()))
        self.assertGreater(result.readability["flesch_reading_ease"], 0)
        self.assertEqual(count_syllables("beautiful"), 3)

    def test_clause_marker_precision(self) -> None:
        """介词 after / 指示代词 that / 连接副词 however 不应被误判为从句标记。"""
        cases = {
            "After lunch, we visited the museum.": (False, []),
            "After school, I play in the park.": (False, []),
            "That day was very cold.": (False, []),
            "However, he left early.": (False, []),
            "The book that I read was good.": (True, ["that"]),
            "I like it because it is fun.": (True, ["because"]),
            "Once you start, you cannot stop.": (True, ["once"]),
            "Once relied on by many people, the system failed.": (False, []),
        }
        for text, (expected_complex, expected_markers) in cases.items():
            result = analyze_text(text, self.lex)
            sentence = result.sentences[0]
            self.assertEqual(sentence.is_complex, expected_complex, text)
            self.assertEqual(sentence.markers, expected_markers, text)

    def test_tunit_and_clause_metrics(self) -> None:
        two = analyze_text("He went home and she stayed at school.", self.lex)
        self.assertEqual(two.syntax["tunit_count"], 2)
        self.assertEqual(two.syntax["avg_tunit_length"], 4.0)
        one = analyze_text("The teachers and the students were happy.", self.lex)
        self.assertEqual(one.syntax["tunit_count"], 1)
        self.assertFalse(one.sentences[0].is_complex)
        for name in SAMPLES:
            s = analyze_text(_load(name), self.lex).syntax
            self.assertEqual(s["tunit_count"], len(analyze_text(_load(name), self.lex).sentences) + s["coordinated_clause_count"], name)
            self.assertEqual(s["clause_count"], s["tunit_count"] + s["subordinate_clause_count"], name)
            self.assertGreaterEqual(s["subordinate_clause_ratio"], 0.0)
            self.assertLessEqual(s["subordinate_clause_ratio"], 1.0)
            self.assertGreater(s["avg_tunit_length"], 0.0)
        b1 = analyze_text(_load("B1"), self.lex).syntax
        self.assertEqual(b1["avg_tunit_length"], round(218 / b1["tunit_count"], 2))

    def test_cefr_order_and_disclaimer(self) -> None:
        results = {name: analyze_text(_load(name), self.lex) for name in SAMPLES}
        scores = [results[name].cefr_estimate["score"] for name in ("A1", "B1", "C2")]
        self.assertEqual(scores, sorted(scores))
        self.assertEqual(results["A1"].cefr_estimate["level"], "A1")
        self.assertEqual(results["B1"].cefr_estimate["level"], "B1")
        self.assertEqual(results["C2"].cefr_estimate["level"], "C2")
        for result in results.values():
            self.assertIn("不是官方 CEFR 测评", result.cefr_estimate["disclaimer"])
            self.assertEqual(len(result.cefr_estimate["evidence"]), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
