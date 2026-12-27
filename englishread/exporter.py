"""生成可下载的 Word 注释版阅读材料（python-docx）。"""

from __future__ import annotations

import io
import os
from datetime import datetime
from typing import Iterator, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from englishread.adaptation import AdaptationReport
from englishread.analyzer import AnalysisResult
from englishread.annotator import AnnotationSelection, VocabularyItem


def iter_segments(text: str, selection: AnnotationSelection) -> Iterator[tuple[str, int, int, Optional[VocabularyItem]]]:
    """按原文位置产出连续片段：plain / over / unknown。"""
    events: list[tuple[int, int, str, Optional[VocabularyItem]]] = []
    for item in selection.over_level:
        for start, end, _ in item.occurrences:
            events.append((start, end, "over", item))
    for item in selection.unknown:
        for start, end, _ in item.occurrences:
            events.append((start, end, "unknown", None))
    events.sort(key=lambda x: x[0])

    cursor = 0
    for start, end, kind, item in events:
        if start < cursor:
            continue
        if start > cursor:
            yield ("plain", cursor, start, None)
        yield (kind, start, end, item)
        cursor = end
    if cursor < len(text):
        yield ("plain", cursor, len(text), None)


def _shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def _set_repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tr_pr.append(tbl_header)


def _set_cell_text(cell, text: str, bold: bool = False, color: Optional[RGBColor] = None, size: int = 9) -> None:
    cell.text = ""
    para = cell.paragraphs[0]
    para.paragraph_format.space_after = Pt(0)
    run = para.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = color


def export_annotated_docx(
    result: AnalysisResult,
    selection: AnnotationSelection,
    adaptation: AdaptationReport,
    output_path: Optional[str] = None,
) -> bytes:
    """构建含高亮原文、编号与文末完整生词表的 Word 文档，返回字节内容。"""
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(1.6)
    section.right_margin = Cm(1.6)
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.8)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    title = doc.add_heading("EnglishRead 注释版阅读材料", level=0)
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

    info_lines = [
        f"目标英语水平：{selection.target_level}    |    全文估计难度：{result.cefr_estimate['level']}（近似辅助估计）",
        f"目标等级及以下词汇覆盖率：{adaptation.coverage}%    |    超纲词：{adaptation.over_level_types} 种 / {adaptation.over_level_tokens} 词次"
        f"（{adaptation.over_level_ratio * 100:.1f}%）",
        f"适配结论：{adaptation.label}",
        f"句法复杂度：平均句长 {result.basic['avg_sentence_length']} 词 | 复杂句比例 {result.syntax['complex_sentence_ratio'] * 100:.1f}%"
        f" | T-unit 平均长度 {result.syntax['avg_tunit_length']} 词（规则近似）",
        "说明：黄色高亮并带上标编号的词为超出目标水平的词汇；灰色高亮为词库未收录 / 待确认词，不判定为高等级词。",
        "免责声明：CEFR 等级为辅助近似估计，不是官方 CEFR 测评；词义与例句来自公开词库，建议教师结合语境核对。",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
    ]
    for line in info_lines:
        p = doc.add_paragraph(line)
        p.paragraph_format.space_after = Pt(2)
        for run in p.runs:
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    doc.add_heading("一、原文（高亮注释版）", level=1)
    segments = list(iter_segments(result.text, selection))
    pos = 0
    for line in result.text.split("\n"):
        line_start, line_end = pos, pos + len(line)
        pos = line_end + 1
        para = doc.add_paragraph()
        para.paragraph_format.space_after = Pt(6)
        para.paragraph_format.line_spacing = 1.35
        for kind, start, end, item in segments:
            if end <= line_start or start >= line_end:
                continue
            s, e = max(start, line_start), min(end, line_end)
            chunk = result.text[s:e]
            if not chunk:
                continue
            if kind == "plain":
                run = para.add_run(chunk)
            elif kind == "over" and item is not None:
                run = para.add_run(chunk)
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
                run.font.color.rgb = RGBColor(0x7C, 0x4A, 0x03)
                run.bold = True
                sup = para.add_run(f"[{item.number}]")
                sup.font.superscript = True
                sup.font.size = Pt(8)
                sup.font.color.rgb = RGBColor(0xB4, 0x53, 0x09)
            else:
                run = para.add_run(chunk)
                run.font.highlight_color = WD_COLOR_INDEX.GRAY_25
                run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    doc.add_heading("二、生词表", level=1)
    headers = ["编号", "原形（等级）", "音标", "词性", "中文释义", "英文例句", "次数"]
    widths = [Cm(1.0), Cm(2.9), Cm(2.6), Cm(1.7), Cm(3.9), Cm(4.5), Cm(0.9)]
    if selection.over_level:
        table = doc.add_table(rows=1, cols=len(headers))
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for idx, (header, width) in enumerate(zip(headers, widths)):
            cell = table.rows[0].cells[idx]
            cell.width = width
            _shade_cell(cell, "1F4E79")
            _set_cell_text(cell, header, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF), size=9)
        _set_repeat_header(table.rows[0])
        for item in selection.over_level:
            cells = table.add_row().cells
            values = [
                str(item.number),
                f"{item.lemma} ({item.level})",
                item.phonetic or "暂缺",
                item.pos or "暂缺",
                item.zh or "词库未提供",
                item.example or "暂缺（Word Atlas 未收录）",
                str(item.count),
            ]
            for idx, (value, width) in enumerate(zip(values, widths)):
                cells[idx].width = width
                _set_cell_text(cells[idx], value, size=8.5)
    else:
        doc.add_paragraph("当前目标水平下未检测到超出等级的词汇。")

    if selection.unknown:
        doc.add_heading("三、词库未收录 / 待确认词汇", level=1)
        doc.add_paragraph("以下词汇未收录于本地 CEFR 词表，按规则标记为待确认，不直接判定为高等级词，建议教师人工核对。")
        utable = doc.add_table(rows=1, cols=3)
        utable.style = "Table Grid"
        for idx, header in enumerate(["原形", "出现次数", "词性"]):
            _shade_cell(utable.rows[0].cells[idx], "64748B")
            _set_cell_text(utable.rows[0].cells[idx], header, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF), size=9)
        for item in selection.unknown:
            cells = utable.add_row().cells
            for idx, value in enumerate([item.lemma, str(item.count), item.pos]):
                _set_cell_text(cells[idx], value, size=9)

    doc.add_paragraph("")
    footer = doc.add_paragraph(
        "数据与许可：CEFR 等级来自 Words-CEFR-Dataset (MIT) 与 Word Atlas (CC BY 4.0)；"
        "音标/释义来自 Word Atlas (CC BY 4.0) 与 ECDICT (MIT)。本材料由 EnglishRead｜英语阅读文本难度评估与智能注释系统自动生成。"
    )
    for run in footer.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

    buffer = io.BytesIO()
    doc.save(buffer)
    data = buffer.getvalue()
    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(data)
    return data
