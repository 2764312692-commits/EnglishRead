"""第一阶段测试：输入处理与基础统计。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from docx import Document  # noqa: E402

from englishread.basic_stats import basic_statistics, sentence_spans, word_tokens  # noqa: E402
from englishread.input_reader import read_uploaded_file, validate_english_text  # noqa: E402

SAMPLE = (
    "Tom is a little boy. He lives near a small school.\n"
    "Every morning, he walks to school with his friend. They like to read books together."
)


class TestStage1(unittest.TestCase):
    def test_basic_statistics(self) -> None:
        stats = basic_statistics(SAMPLE)
        self.assertEqual(stats["word_count"], 26)
        self.assertEqual(stats["sentence_count"], 4)
        self.assertEqual(stats["unique_word_count"], 22)
        self.assertGreater(stats["avg_sentence_length"], 5)
        self.assertGreater(stats["avg_word_length"], 2)
        self.assertEqual(stats["paragraph_count"], 2)

    def test_word_tokens_offsets(self) -> None:
        tokens = word_tokens(SAMPLE)
        self.assertEqual(len(tokens), 26)
        self.assertEqual(SAMPLE[tokens[0].start:tokens[0].end], "Tom")
        self.assertEqual(tokens[0].normalized, "tom")
        self.assertEqual(tokens[-1].sentence_index, 3)

    def test_sentence_spans(self) -> None:
        spans = sentence_spans(SAMPLE)
        self.assertEqual(len(spans), 4)
        self.assertTrue(SAMPLE[spans[0][0]:spans[0][1]].startswith("Tom is"))

    def test_validate_empty_and_non_english(self) -> None:
        err, _ = validate_english_text("   ")
        self.assertIsNotNone(err)
        err, _ = validate_english_text("这是一个纯中文段落，没有任何英文内容，用于测试语言检测功能。")
        self.assertIsNotNone(err)
        err, warnings = validate_english_text(SAMPLE)
        self.assertIsNone(err)
        self.assertTrue(any("词数较少" in w for w in warnings))

    def test_read_txt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(SAMPLE)
            with open(path, "rb") as f:
                result = read_uploaded_file((os.path.basename(path), f.read()))
            self.assertTrue(result.ok)
            self.assertEqual(result.text, SAMPLE)

    def test_read_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.docx")
            doc = Document()
            doc.add_paragraph("Tom is a little boy.")
            doc.add_paragraph("He lives near a small school.")
            doc.save(path)
            with open(path, "rb") as f:
                result = read_uploaded_file((os.path.basename(path), f.read()))
            self.assertTrue(result.ok)
            self.assertIn("Tom is a little boy.", result.text)
            self.assertEqual(basic_statistics(result.text)["word_count"], 11)

    def test_unsupported_and_broken_file(self) -> None:
        err = read_uploaded_file(("notes.pdf", b"%PDF-1.4"))
        self.assertIsNotNone(err.error)
        err = read_uploaded_file(("broken.docx", b"not a docx"))
        self.assertIsNotNone(err.error)


if __name__ == "__main__":
    unittest.main(verbosity=2)
