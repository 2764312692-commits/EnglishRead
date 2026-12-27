"""EnglishRead Streamlit 应用：输入、难度评估、注释、适配分析、调整前后对比与导出。"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st
from streamlit.components.v1 import declare_component

from englishread.adaptation import analyze_fit
from englishread.analyzer import CEFR_ORDER, AnalysisResult, analyze_text
from englishread.annotator import render_highlighted_html, select_vocabulary
from englishread.charts import cefr_distribution_chart, coverage_chart
from englishread.comparison import check_content_preservation, compare_adaptations
from englishread.exporter import export_annotated_docx
from englishread.input_reader import InputResult, normalize_text, read_uploaded_file, validate_english_text
from englishread.lexicon import get_lexicon

_COMPONENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "englishread", "components", "highlight_reader")
_highlight_component = declare_component("englishread_highlight_reader", path=_COMPONENT_DIR)

st.set_page_config(page_title="EnglishRead｜英语阅读文本难度评估与智能注释系统", page_icon="📖", layout="wide")


def _inject_css() -> None:
    st.markdown(
        """
        <style>
        .stApp { background: #f6f8fb; }
        .hero {
            background: linear-gradient(135deg, #1f4e79 0%, #2b7a9b 100%);
            color: #fff; padding: 2.2rem 2rem; border-radius: 16px; margin-bottom: 1.5rem;
        }
        .hero h1 { margin: 0 0 0.4rem 0; font-size: 2rem; }
        .hero p { margin: 0; opacity: .92; }
        .card {
            background: #fff; border: 1px solid #e4eaf2; border-radius: 12px;
            padding: 1.1rem 1.2rem; margin-bottom: 0.8rem;
        }
        .metric-box {
            background: #fff; border: 1px solid #e4eaf2; border-radius: 10px;
            padding: 0.9rem 1rem; text-align: center;
        }
        .metric-value { font-size: 1.45rem; font-weight: 700; color: #1f4e79; }
        .metric-label { font-size: 0.8rem; color: #64748b; margin-top: 0.2rem; }
        .cefr-banner {
            background: linear-gradient(135deg, #e8f4fb 0%, #eef7f1 100%);
            border: 1px solid #cfe3f0; border-radius: 12px; padding: 1.2rem 1.5rem;
            display: flex; align-items: center; gap: 1.5rem;
        }
        .cefr-badge {
            font-size: 2.6rem; font-weight: 800; color: #1f4e79; line-height: 1;
            background: #fff; border: 2px solid #1f4e79; border-radius: 12px; padding: 0.5rem 1.2rem;
        }
        .tag { display:inline-block; background:#e8f3fa; color:#1f4e79; padding:2px 9px; border-radius:99px; font-size:.78rem; margin-right:6px; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _init_state() -> None:
    defaults = {
        "input_text": "",
        "source_name": "",
        "upload_warnings": [],
        "upload_error": None,
        "chosen_level": "B1",
        "analysis_result": None,
        "analyzed_target": "",
        "analysis_done": False,
        "selected_lemma": None,
        "uploader_seq": 0,
        "adjusted_text": "",
        "comparison": None,
        "comparison_target": "",
        "comparison_after_fit": None,
        "comparison_after_result": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _on_upload_change(uploader_key: str) -> None:
    uploaded = st.session_state.get(uploader_key)
    if uploaded is None:
        return
    result: InputResult = read_uploaded_file(uploaded)
    if result.error:
        st.session_state["upload_error"] = result.error
        st.session_state["upload_warnings"] = []
    else:
        st.session_state["input_text"] = result.text
        st.session_state["text_area"] = result.text
        st.session_state["source_name"] = result.source_name
        st.session_state["upload_warnings"] = result.warnings
        st.session_state["upload_error"] = None
        st.session_state["analysis_done"] = False


def _on_target_change(widget_key: str) -> None:
    st.session_state["chosen_level"] = st.session_state[widget_key]


def _target_picker(prompt: str, widget_key: str) -> str:
    st.selectbox(
        prompt, CEFR_ORDER,
        index=CEFR_ORDER.index(st.session_state["chosen_level"]),
        key=widget_key, on_change=_on_target_change, args=(widget_key,),
    )
    return st.session_state["chosen_level"]


def _on_clear_click() -> None:
    st.session_state["input_text"] = ""
    st.session_state["text_area"] = ""
    st.session_state["source_name"] = ""
    st.session_state["upload_warnings"] = []
    st.session_state["upload_error"] = None
    st.session_state["analysis_result"] = None
    st.session_state["analysis_done"] = False
    st.session_state["selected_lemma"] = None
    st.session_state["docx_bytes"] = None
    st.session_state["adjusted_text"] = ""
    st.session_state["adjusted_text_area"] = ""
    st.session_state["comparison"] = None
    st.session_state["comparison_target"] = ""
    st.session_state["comparison_after_fit"] = None
    st.session_state["comparison_after_result"] = None
    st.session_state["uploader_seq"] = st.session_state.get("uploader_seq", 0) + 1


def _on_copy_original() -> None:
    """将原文复制到调整后文本框，便于在保留内容的前提下逐句改写。"""
    st.session_state["adjusted_text_area"] = st.session_state.get("input_text", "")
    st.session_state["comparison"] = None


def _page_home() -> None:
    st.markdown(
        """
        <div class="hero">
          <h1>EnglishRead｜英语阅读文本难度评估与智能注释系统</h1>
          <p>English Reading Text Difficulty Assessment and Intelligent Annotation System</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown('<div class="card"><h4>📥 文本输入</h4><p>粘贴英文文章，或上传 TXT / DOCX 文件；支持清空与重新分析。</p></div>', unsafe_allow_html=True)
    with col2:
        st.markdown('<div class="card"><h4>📊 难度评估</h4><p>统计词数、句数、句长、词长、词汇等级分布、覆盖率、句法复杂度与可读性，给出 CEFR 近似等级及判断依据。</p></div>', unsafe_allow_html=True)
    with col3:
        st.markdown('<div class="card"><h4>📝 智能注释</h4><p>识别超出目标水平的词汇，生成释义、音标、例句与可下载的 Word 注释版材料。</p></div>', unsafe_allow_html=True)

    st.info("系统已通过最终验收：文本分析 → 分析结果 → 注释阅读 → 适配建议 → 调整前后对比 → 导出材料，7 个页面全部可用；详见 docs/ACCEPTANCE_REPORT.md 与 docs/TEST_RESULTS.md。")
    lex = get_lexicon()
    stats = lex.stats()
    st.caption(
        f"本地词库：{stats['lemma_words']:,} 个 CEFR 分级原形词 · {stats['dictionary_words']:,} 条英汉词典条目"
        f" · {stats['inflection_rules']:,} 条词形还原规则（无需收费 API）"
    )


def _metric_row(items: list[tuple[str, object]]) -> None:
    cols = st.columns(4)
    for idx, (label, value) in enumerate(items):
        with cols[idx % 4]:
            st.markdown(f'<div class="metric-box"><div class="metric-value">{value}</div><div class="metric-label">{label}</div></div>', unsafe_allow_html=True)
    st.write("")


def _page_analysis() -> None:
    st.header("文本分析")
    st.caption("文本输入与难度分析：粘贴英文文章或上传 TXT / DOCX 文件，选择目标英语水平后点击「开始分析」。")

    uploader_key = f"file_uploader_{st.session_state['uploader_seq']}"
    st.file_uploader("上传 TXT 或 DOCX 文件", type=["txt", "docx"], key=uploader_key,
                     on_change=_on_upload_change, args=(uploader_key,))
    if st.session_state["upload_error"]:
        st.error(st.session_state["upload_error"])
    for warning in st.session_state["upload_warnings"]:
        st.warning(warning)

    text = st.text_area(
        "英文阅读文本",
        height=260,
        placeholder="在此粘贴英文文章，例如：The little girl walked to school every morning...",
        key="text_area",
    )
    st.session_state["input_text"] = text

    col_level, col_run, col_clear = st.columns([1.2, 1.2, 1])
    with col_level:
        target = _target_picker("目标英语水平", "target_input")
    with col_run:
        run_clicked = st.button("开始分析", type="primary", width="stretch")
    with col_clear:
        st.button("清空文本", width="stretch", on_click=_on_clear_click)

    if st.session_state["source_name"]:
        st.caption(f"当前来源：{st.session_state['source_name']}")
    else:
        st.caption("提示：可使用 samples/ 中的三篇不同难度测试文本进行验证")

    if run_clicked:
        cleaned = normalize_text(text)
        error, warnings = validate_english_text(cleaned)
        if error:
            st.session_state["analysis_done"] = False
            st.session_state["analysis_result"] = None
            st.error(error)
        else:
            for warning in warnings:
                st.warning(warning)
            with st.spinner("正在分析词汇等级、句法复杂度与可读性..."):
                st.session_state["input_text"] = cleaned
                st.session_state["analysis_result"] = analyze_text(cleaned)
                st.session_state["analyzed_target"] = target
                st.session_state["analysis_done"] = True
            st.success("分析完成，请前往「分析结果」查看完整报告。")


def _page_results() -> None:
    result: AnalysisResult | None = st.session_state.get("analysis_result")
    if result is None:
        st.info("尚未完成分析，请先在「文本分析」页粘贴或上传文本并点击「开始分析」。")
        return

    est = result.cefr_estimate
    st.header("分析结果")
    st.markdown(
        f"""
        <div class="cefr-banner">
          <div class="cefr-badge">{est['level']}</div>
          <div>
            <div style="font-size:1.15rem;font-weight:700;color:#1f4e79;">CEFR 近似等级（辅助估计）</div>
            <div style="color:#475569;margin-top:4px;">综合得分 {est['score']} / 6 · 置信度：{est['confidence']}</div>
            <div style="color:#b45309;font-size:.85rem;margin-top:6px;">⚠ {est['disclaimer']}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write("")

    st.subheader("基础统计")
    b = result.basic
    _metric_row([
        ("总词数", b["word_count"]), ("总句数", b["sentence_count"]),
        ("平均句长（词/句）", b["avg_sentence_length"]), ("平均单词长度（字母）", b["avg_word_length"]),
        ("不重复词数", b["unique_word_count"]), ("词汇多样性 (TTR)", b["lexical_diversity"]),
        ("最长句（词）", b["longest_sentence_words"]), ("段落数", b["paragraph_count"]),
    ])

    st.subheader("判断依据（四项指标加权）")
    st.dataframe(
        [
            {"指标": e["indicator"], "实测值": e["value"], "对应等级": e["implied_level"],
             "权重": f"{e['weight']:.0%}", "说明": e["note"]}
            for e in est["evidence"]
        ],
        width="stretch", hide_index=True,
        column_config={
            "指标": st.column_config.TextColumn(width=210),
            "实测值": st.column_config.TextColumn(width=230),
            "对应等级": st.column_config.TextColumn(width=80),
            "权重": st.column_config.TextColumn(width=60),
            "说明": st.column_config.TextColumn(width=410),
        },
    )

    st.subheader("词汇难度分布")
    col1, col2 = st.columns(2)
    with col1:
        st.pyplot(cefr_distribution_chart(result), width="stretch")
    with col2:
        st.pyplot(coverage_chart(result), width="stretch")

    v = result.vocabulary
    st.caption(
        f"实词 CEFR 均值：{v['content_avg_cefr_num']} · B2 及以上实词占比：{v['content_b2_plus_ratio'] * 100:.1f}%"
        f" · 未知/待确认词形：{v['unknown_count']} 个（{v['unknown_percentage']}%，未直接判为高等级词）"
    )

    st.subheader("句法复杂度（规则近似）")
    s, r = result.syntax, result.readability
    _metric_row([
        ("从句/连词标记数", s["subordinate_clause_count"]),
        ("复杂句比例", f"{s['complex_sentence_ratio'] * 100:.1f}%"),
        ("T-unit 数（近似）", s["tunit_count"]),
        ("T-unit 平均长度（词）", s["avg_tunit_length"]),
        ("从句比例（从句/全部分句）", f"{s['subordinate_clause_ratio'] * 100:.1f}%"),
        ("从句密度（分句/T-unit）", s["clauses_per_tunit"]),
        ("被动语态数", s["passive_voice_count"]),
        ("长句数（>25词）", s["long_sentence_count"]),
    ])
    st.caption(
        "规则说明：从句/关系词标记需在其后至逗号、分号或句末之前出现定式动词（或情态动词），"
        "因此 After lunch, we... 中的介词 after 不计为从句；复杂句比例 = 含从句/关系词标记的句子数 ÷ 总句数；"
        "T-unit（最小终端单位）按「每句 1 个 + 并列连词引导的独立分句」近似切分，"
        "T-unit 平均长度 = 总词数 ÷ T-unit 数；从句比例 = 从句数 ÷（T-unit 数 + 从句数）。"
    )

    st.subheader("可读性指标")
    _metric_row([
        ("Flesch Reading Ease", r["flesch_reading_ease"]),
        ("Flesch-Kincaid 年级", r["flesch_kincaid_grade"]),
        ("Gunning Fog 指数", r["gunning_fog"]),
        ("平均音节数/词", r["avg_syllables_per_word"]),
    ])
    st.caption(
        "公式：Flesch Reading Ease = 206.835 − 1.015×平均句长 − 84.6×平均音节数；"
        "Flesch-Kincaid 年级 = 0.39×平均句长 + 11.8×平均音节数 − 15.59；"
        "Gunning Fog = 0.4×(平均句长 + 100×复杂词占比)；音节数为启发式估算。"
        "可读性公式来自英文阅读研究，与 CEFR 并无官方换算关系，此处仅作为辅助证据之一。"
    )


def _word_detail_card(item) -> None:
    st.markdown(
        f"""
        <div class="card" style="border-left:4px solid #e0a800;">
          <div style="font-size:1.3rem;font-weight:700;color:#1f4e79;">{item.number}. {item.lemma}
            <span class="tag">{item.level}</span><span class="tag">出现 {item.count} 次</span>
          </div>
          <div style="color:#475569;margin-top:6px;"><b>音标：</b>{item.phonetic or '暂缺'} &nbsp;&nbsp; <b>词性：</b>{item.pos or '暂缺'}</div>
          <div style="margin-top:6px;"><b>中文释义：</b>{item.zh or '词库未提供中文释义'}</div>
          <div style="margin-top:6px;"><b>英文释义：</b>{item.en_def or '词库未提供英文释义'}</div>
          <div style="margin-top:6px;"><b>英文例句：</b>{item.example or '该词未收录于例句库（Word Atlas），暂缺例句'}</div>
          <div style="color:#94a3b8;font-size:.78rem;margin-top:8px;">数据来源：{item.source or '—'}；词典：{item.dict_source or '—'}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _page_annotated() -> None:
    result: AnalysisResult | None = st.session_state.get("analysis_result")
    if result is None:
        st.info("尚未完成分析，请先在「文本分析」页粘贴或上传文本并点击「开始分析」。")
        return

    st.header("注释阅读")
    target = _target_picker("目标英语水平", "target_annotated")
    selection = select_vocabulary(result, target)
    cov = result.vocabulary["coverage_by_level"][target]
    _metric_row([
        ("目标等级及以下覆盖率", f"{cov}%"),
        ("超纲词种数", len(selection.over_level)),
        ("超纲词出现次数", selection.over_level_token_count),
        ("未知/待确认词种数", len(selection.unknown)),
    ])

    clicked_lemma = _highlight_component(
        passage_html=render_highlighted_html(result.text, selection, st.session_state["selected_lemma"]),
        key="highlight_reader",
        height=420,
    )
    if clicked_lemma:
        st.session_state["selected_lemma"] = clicked_lemma

    st.subheader("点击查词")
    selected = st.session_state.get("selected_lemma")
    if selected and selected in selection.lemma_to_item:
        _word_detail_card(selection.lemma_to_item[selected])
    else:
        st.caption("点击上方原文中的任一橙色高亮词，即可在此查看原形、音标、词性、中文释义与英文例句。")

    st.subheader("完整生词表")
    if selection.over_level:
        glossary = [
            {
                "编号": item.number, "原形": item.lemma, "等级": item.level,
                "出现次数": item.count, "音标": item.phonetic or "暂缺",
                "词性": item.pos or "暂缺", "中文释义": item.zh or "词库未提供",
                "英文例句": item.example or "暂缺（Word Atlas 未收录）",
                "等级来源": item.source,
            }
            for item in selection.over_level
        ]
        df = pd.DataFrame(glossary)
        st.dataframe(df, width="stretch", hide_index=True)
        st.download_button(
            "下载生词表 CSV",
            data=df.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"EnglishRead_glossary_{target}.csv",
            mime="text/csv",
        )
    else:
        st.success("当前目标水平下未检测到超出等级的词汇。")

    if selection.unknown:
        with st.expander(f"词库未收录 / 待确认词汇（{len(selection.unknown)} 个，不判为高等级词）"):
            st.dataframe(
                [{"原形": u.lemma, "出现次数": u.count, "词性": u.pos} for u in selection.unknown],
                width="stretch", hide_index=True,
            )


def _page_fit() -> None:
    result: AnalysisResult | None = st.session_state.get("analysis_result")
    if result is None:
        st.info("尚未完成分析，请先在「文本分析」页粘贴或上传文本并点击「开始分析」。")
        return

    st.header("适配建议")
    st.caption("目标水平适配分析：根据覆盖率、超纲词负荷与句法复杂度给出选材建议。")
    target = _target_picker("目标英语水平", "target_fit")
    selection = select_vocabulary(result, target)
    fit = analyze_fit(result, selection)

    color = "#15803d" if fit.suitable else "#b45309"
    st.markdown(
        f"""
        <div class="card" style="border-left:5px solid {color};">
          <div style="font-size:1.2rem;font-weight:700;color:{color};">{fit.label}</div>
          <div style="color:#475569;margin-top:6px;">目标水平 {target} · 全文估计难度 {result.cefr_estimate['level']}（辅助估计，非官方 CEFR 测评）</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    _metric_row([
        ("目标等级及以下覆盖率", f"{fit.coverage}%"),
        ("超纲词种数", fit.over_level_types),
        ("超纲词次 / 占比", f"{fit.over_level_tokens} / {fit.over_level_ratio * 100:.1f}%"),
        ("复杂句比例", f"{result.syntax['complex_sentence_ratio'] * 100:.1f}%"),
    ])
    st.caption(
        f"句法参考：T-unit 平均长度 {result.syntax['avg_tunit_length']} 词（近似）· "
        f"从句比例 {result.syntax['subordinate_clause_ratio'] * 100:.1f}% · 长句（>25 词）{result.syntax['long_sentence_count']} 句 · "
        f"被动语态 {result.syntax['passive_voice_count']} 处"
    )

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("数据依据")
        for i, reason in enumerate(fit.reasons, start=1):
            st.markdown(f"{i}. {reason}")
    with col2:
        st.subheader("教学与选材建议")
        for i, suggestion in enumerate(fit.suggestions, start=1):
            st.markdown(f"{i}. {suggestion}")
        st.caption(
            f"判定参考线（教学选材参考，不是官方 CEFR 标准）：独立阅读覆盖率 ≥{fit.thresholds['independent_coverage']}%、"
            f"超纲词占比 ≤{fit.thresholds['independent_over_ratio'] * 100:.0f}%、"
            f"复杂句比例 ≤{fit.thresholds['independent_complex_ratio'] * 100:.0f}%；"
            f"配合注释覆盖率 ≥{fit.thresholds['glossary_coverage']}%、超纲词占比 ≤{fit.thresholds['glossary_over_ratio'] * 100:.0f}%。"
        )

    st.subheader("可能影响阅读理解的复杂句（按难度排序）")
    if fit.difficult_sentences:
        st.dataframe(
            [
                {
                    "句序": d.index, "词数": d.word_count,
                    "从句/连词标记": "、".join(d.markers) or "—",
                    "超纲词数": d.over_level_count,
                    "原句": d.text,
                }
                for d in fit.difficult_sentences
            ],
            width="stretch", hide_index=True,
        )
    else:
        st.success("未检测到明显复杂的长句。")


def _page_comparison() -> None:
    """原文、教师调整后文本与调整后重新评估结果的对照页。"""
    result: AnalysisResult | None = st.session_state.get("analysis_result")
    if result is None:
        st.info("尚未完成分析，请先在「文本分析」页粘贴或上传文本并点击「开始分析」。")
        return

    st.header("调整前后对比")
    st.caption(
        "在原文基础上替换超纲词、拆分长句，同时保留核心观点、关键信息（人物/事物/数字）与逻辑关系；"
        "前后使用同一目标水平与同一套统计规则，保证指标可比较。"
    )
    target = _target_picker("目标英语水平（前后统一，更改后需重新评估）", "target_comparison")
    # Streamlit 会在页面切换时回收未渲染 widget 的状态；用持久值恢复调整后文本，
    # 避免切换目标水平后按提示重新评估时文本被清空。
    if "adjusted_text_area" not in st.session_state:
        st.session_state["adjusted_text_area"] = st.session_state.get("adjusted_text", "")
    lex = get_lexicon()

    st.subheader("1. 原文（来自「文本分析」页，未修改）")
    st.text_area("原文（只读）", value=result.text, height=170, disabled=True, key="original_readonly")
    before_sel = select_vocabulary(result, target)
    before_fit = analyze_fit(result, before_sel)
    st.caption(
        f"原文评估结果：{before_fit.label} · 目标覆盖率 {before_fit.coverage}% · "
        f"超纲词 {before_fit.over_level_types} 种 · 复杂句比例 {result.syntax['complex_sentence_ratio'] * 100:.1f}%"
    )

    st.subheader("2. 调整后文本（教师改写版本）")
    st.button("复制原文作为调整起点", on_click=_on_copy_original, key="copy_original")
    adjusted = st.text_area(
        "调整后文本",
        height=240,
        placeholder="建议从原文逐句改写：优先替换超纲词、拆分长句，保留原句要点与转折/因果/时序连接词……",
        key="adjusted_text_area",
    )
    st.session_state["adjusted_text"] = adjusted
    with st.expander("改写线索（来自原文超纲词与复杂句，避免整段删除）"):
        top_words = sorted(before_sel.over_level, key=lambda i: (-i.count, -i.level_num))[:8]
        if top_words:
            st.markdown("**高频超纲词**：" + "、".join(
                f"{i.lemma}（{i.level}，{i.count}次，{i.zh or '释义暂缺'}）" for i in top_words
            ))
        if before_fit.difficult_sentences:
            st.markdown("**优先拆解的复杂句**：")
            for d in before_fit.difficult_sentences[:3]:
                st.markdown(f"- 第 {d.index} 句（{d.word_count} 词，{d.over_level_count} 个超纲词）：{d.text}")

    st.subheader("3. 重新评估调整后文本")
    evaluate_clicked = st.button("重新评估调整后文本", type="primary")
    if evaluate_clicked:
        cleaned = normalize_text(adjusted)
        error, warnings = validate_english_text(cleaned)
        if error:
            st.session_state["comparison"] = None
            st.error(error)
        else:
            for warning in warnings:
                st.warning(warning)
            with st.spinner("正按与原文相同的规则重新评估调整后文本..."):
                after_result = analyze_text(cleaned, lex)
                after_sel = select_vocabulary(after_result, target)
                after_fit = analyze_fit(after_result, after_sel)
                comp = compare_adaptations(result, before_sel, before_fit,
                                           after_result, after_sel, after_fit)
                st.session_state["comparison"] = comp
                st.session_state["comparison_target"] = target
                st.session_state["comparison_after_fit"] = after_fit
                st.session_state["comparison_after_result"] = after_result
            st.success("调整后文本已重新评估，下方为独立结果与前后对比。")

    comp: object | None = st.session_state.get("comparison")
    if comp is None:
        st.caption("填写调整后文本并点击「重新评估调整后文本」后，将显示重新评估结果、指标对比与剩余问题。")
        return
    if st.session_state.get("comparison_target") != target:
        st.warning(f"目标水平已改为 {target}，与上次评估不一致；为保证前后同口径，请重新点击「重新评估调整后文本」。")
        return

    after_fit = st.session_state["comparison_after_fit"]
    after_result = st.session_state["comparison_after_result"]

    st.subheader("4. 调整后文本的重新评估结果（独立计算）")
    st.markdown(
        f"""
        <div class="card" style="border-left:5px solid #2b7a9b;">
          <div style="font-size:1.12rem;font-weight:700;color:#1f4e79;">{after_fit.label}</div>
          <div style="color:#475569;margin-top:6px;">目标水平 {target} · 全文估计难度 {after_result.cefr_estimate['level']}（辅助估计，非官方 CEFR 测评）</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    _metric_row([
        ("目标等级及以下覆盖率", f"{after_fit.coverage}%"),
        ("超纲词种数", after_fit.over_level_types),
        ("超纲词次 / 占比", f"{after_fit.over_level_tokens} / {after_fit.over_level_ratio * 100:.1f}%"),
        ("复杂句比例", f"{after_result.syntax['complex_sentence_ratio'] * 100:.1f}%"),
    ])

    st.subheader("5. 调整前后对比结论")
    status_color = "#15803d" if comp.progress_status == "达标" else ("#b45309" if "改善" in comp.progress_status else "#b91c1c")
    st.markdown(
        f"""
        <div class="card" style="border-left:5px solid {status_color};">
          <div style="font-size:1.15rem;font-weight:700;color:{status_color};">{comp.progress_label}</div>
          <div style="color:#475569;margin-top:6px;">
            原文适配结论：{comp.before_label} &nbsp;→&nbsp; 调整后适配结论：{comp.after_label}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**已实现的改善**")
        for item in comp.improvements or ["未检测到明显改善。"]:
            st.markdown(f"- {item}")
        if comp.regressions:
            st.markdown("**出现的下降**")
            for item in comp.regressions:
                st.markdown(f"- {item}")
    with col2:
        st.markdown("**仍未达到推荐标准的问题与依据**")
        for item in comp.remaining_issues or ["各项推荐标准均已达到。"]:
            st.markdown(f"- {item}")
        st.caption("推荐标准（教学选材参考，非官方 CEFR 标准）：独立阅读覆盖率 ≥95%、超纲词占比 ≤5%、复杂句比例 ≤35%；配合注释覆盖率 ≥88%、超纲词占比 ≤12%。")
    if comp.advisories:
        for item in comp.advisories:
            st.caption(item)

    st.markdown("**下一步调整建议（基于调整后文本）**")
    for i, tip in enumerate(comp.next_steps, start=1):
        st.markdown(f"{i}. {tip}")

    st.markdown("**指标对比表（覆盖率变化以百分点表示）**")
    st.dataframe(
        comp.metric_rows, width="stretch", hide_index=True,
        column_config={
            "指标": st.column_config.TextColumn(width=170),
            "原文": st.column_config.TextColumn(width=110),
            "调整后文本": st.column_config.TextColumn(width=110),
            "变化": st.column_config.TextColumn(width=120),
            "判断依据/参考线": st.column_config.TextColumn(width=490),
        },
    )

    st.markdown("**核心信息与逻辑关系保留度核验（字面匹配）**")
    p = comp.content_preservation
    _metric_row([
        ("核心实词保留率", f"{p['content_word_retention']:.1f}%"),
        ("逻辑连接词保留率", f"{p['marker_retention']:.1f}%"),
        ("数字/关键信息保留率", f"{p['number_retention']:.1f}%"),
        ("调整后词数占比", f"{p['word_count_ratio']:.1f}%"),
    ])
    with st.expander("保留率是怎么算出来的（计算方式）"):
        for formula in p.get("formulas", {}).values():
            st.markdown(f"- {formula}")
        st.markdown(
            f"- 本次匹配：原文核心实词 {p['original_content_words']} 个，调整后文本仍按原形匹配到 "
            f"{p['retained_content_words']} 个；原文逻辑连接词 {len(p['original_markers'])} 个；"
            f"原文数字 {len(p['original_numbers'])} 个。"
        )
    if p["warnings"]:
        for warning in p["warnings"]:
            st.error(warning)
    else:
        st.info(
            "自动核验未发现明显的字面删减信号（核心实词、逻辑连接词与关键数据大部分仍能按字面匹配）。"
            "但这只是词汇匹配结果，不等于语义保留：同义替换、改述或合并表述都可能未被匹配到。"
        )
    st.warning(
        "语义是否完整保留无法由词表匹配可靠判断，建议人工核查：对照原文逐段确认主要观点、核心事实、"
        "逻辑连接关系与关键数据在调整后文本中是否仍被准确表达（同义替换不等于信息丢失，词汇未匹配也不等于语义丢失）。"
    )
    if p["missing_content_words"]:
        missing = p["missing_content_words"]
        shown = "、".join(missing[:30])
        more = f" 等共 {len(missing)} 个" if len(missing) > 30 else f"（共 {len(missing)} 个）"
        st.caption(
            "原文核心实词中未在调整后文本按原形匹配到的词：" + shown + more +
            "。未匹配可能来自同义替换/改述，也可能是信息被删减，需人工确认。"
        )
    if p["missing_markers"]:
        st.caption("原文中未保留的逻辑连接词：" + "、".join(p["missing_markers"]))
    if p["missing_numbers"]:
        st.caption("原文中未保留的数字/数据：" + "、".join(p["missing_numbers"]))

    st.caption(comp.rules_note)
    st.caption("本对比基于本地词表与规则计算，仅供教学选材参考，不是官方 CEFR 测评。")


def _page_export() -> None:
    result: AnalysisResult | None = st.session_state.get("analysis_result")
    if result is None:
        st.info("尚未完成分析，请先在「文本分析」页粘贴或上传文本并点击「开始分析」。")
        return

    st.header("导出材料")
    st.caption("导出注释版 Word 阅读材料：高亮原文、上标编号、完整生词表与待确认词表。")
    target = _target_picker("目标英语水平", "target_export")
    selection = select_vocabulary(result, target)
    fit = analyze_fit(result, selection)

    st.markdown(
        """
        <div class="card">
          <b>导出内容：</b>原始英语文章（超纲词黄色高亮 + 上标编号，未知词灰色高亮）、
          文末完整生词表（编号、原形、等级、音标、词性、中文释义、英文例句、出现次数）、
          待确认词表，以及本次难度与适配摘要。
        </div>
        """,
        unsafe_allow_html=True,
    )
    _metric_row([
        ("目标水平", target),
        ("高亮词种数", len(selection.over_level)),
        ("待确认词种数", len(selection.unknown)),
        ("适配结论", "适合" if fit.suitable else "需辅助"),
    ])

    if st.button("生成 Word 注释版材料", type="primary"):
        with st.spinner("正在生成 Word 文档..."):
            st.session_state["docx_bytes"] = export_annotated_docx(result, selection, fit)
            st.session_state["docx_target"] = target
        st.success("Word 文档已生成，可点击下方按钮下载。")

    docx_bytes = st.session_state.get("docx_bytes")
    if docx_bytes and st.session_state.get("docx_target") == target:
        st.download_button(
            "下载 Word 注释版材料（.docx）",
            data=docx_bytes,
            file_name=f"EnglishRead_annotated_{target}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
        )
    else:
        st.caption("点击上方「生成 Word 注释版材料」后即可下载；若更改目标水平，请重新生成。")


def main() -> None:
    _inject_css()
    _init_state()
    with st.sidebar:
        st.title("📖 EnglishRead")
        st.caption("英语阅读文本难度评估与智能注释系统")
        page = st.radio("导航", ["首页", "文本分析", "分析结果", "注释阅读", "适配建议", "调整前后对比", "导出材料"], label_visibility="collapsed")
        st.divider()
        st.caption("最终验收版 · 7 个功能页面")
    if page == "首页":
        _page_home()
    elif page == "文本分析":
        _page_analysis()
    elif page == "分析结果":
        _page_results()
    elif page == "注释阅读":
        _page_annotated()
    elif page == "适配建议":
        _page_fit()
    elif page == "调整前后对比":
        _page_comparison()
    else:
        _page_export()


if __name__ == "__main__":
    main()
