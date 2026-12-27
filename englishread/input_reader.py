"""英文文本输入、TXT/DOCX 文件读取与内容校验。"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any, Optional

SUPPORTED_EXTENSIONS = {".txt", ".docx"}
MAX_CHARS = 200_000
MIN_ENGLISH_WORDS = 10

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_ENGLISH_LETTER_RE = re.compile(r"[A-Za-z]")
_WORD_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")


@dataclass
class InputResult:
    """文件读取结果。"""

    text: str = ""
    source_name: str = ""
    warnings: list[str] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.text.strip())


def normalize_text(text: str) -> str:
    """统一换行并移除控制字符，尽量保留原文排版。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch for ch in text if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return text.strip()


def read_uploaded_file(uploaded: Any) -> InputResult:
    """读取 Streamlit UploadedFile 或 (filename, bytes) 元组中的 TXT/DOCX 内容。"""
    if isinstance(uploaded, tuple):
        name, data = uploaded
    else:
        name = getattr(uploaded, "name", "")
        data = uploaded.getvalue()

    result = InputResult(source_name=name)
    lower_name = name.lower()

    if "." not in lower_name or lower_name.rsplit(".", 1)[1] not in {"txt", "docx"}:
        result.error = f"不支持的文件格式：{name}。仅支持 .txt 和 .docx 文件。"
        return result

    if not data:
        result.error = "上传的文件为空，请重新选择文件。"
        return result

    try:
        if lower_name.endswith(".txt"):
            result.text = _decode_txt(data, result.warnings)
        else:
            result.text = _read_docx(data)
    except Exception as exc:  # noqa: BLE001 - 面向用户的友好错误提示
        result.error = f"读取文件失败（{type(exc).__name__}）：请确认文件未损坏且为有效的 TXT/DOCX 文件。"
        return result

    result.text = normalize_text(result.text)
    if len(result.text) > MAX_CHARS:
        result.text = result.text[:MAX_CHARS]
        result.warnings.append(f"文本超过 {MAX_CHARS:,} 字符，已截断至前 {MAX_CHARS:,} 字符以保证响应速度。")
    return result


def _decode_txt(data: bytes, warnings: list[str]) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    warnings.append("无法自动识别编码，已使用替换字符解码，部分字符可能显示异常。")
    return data.decode("utf-8", errors="replace")


def _read_docx(data: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(data))
    parts: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def validate_english_text(text: str) -> tuple[Optional[str], list[str]]:
    """校验文本是否为可用的英文阅读材料，返回 (错误, 警告列表)。"""
    text = normalize_text(text)
    warnings: list[str] = []

    if not text:
        return "请先粘贴英文文章或上传 TXT/DOCX 文件。", warnings

    words = _WORD_RE.findall(text)
    english_letters = len(_ENGLISH_LETTER_RE.findall(text))
    cjk_chars = len(_CJK_RE.findall(text))

    if english_letters < 30 or len(words) < MIN_ENGLISH_WORDS:
        return "未检测到足够的英文单词（至少需 10 个英文词），请输入英文阅读材料而不是空白、符号或中文内容。", warnings

    if cjk_chars > english_letters * 0.4:
        return "检测到大量中文字符，本系统仅分析英文阅读文本；请粘贴英文原文。", warnings

    if len(words) < 60:
        warnings.append("文本词数较少（不足 60 词），难度估计与词汇覆盖率可能不够稳定。")
    if len(text) > MAX_CHARS:
        return f"文本过长（超过 {MAX_CHARS:,} 字符），请分段输入后分别分析。", warnings

    return None, warnings
