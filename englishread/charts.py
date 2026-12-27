"""分析结果可视化图表（Matplotlib）。

中文显示：项目内置一份 Noto Sans SC（SIL OFL 1.1）子集字体
``assets/NotoSansSC-Regular-subset.ttf``，运行时通过 ``font_manager.addfont`` 注册，
并排在字体回退链首位。这样在未安装中文字体的 Linux 容器 / 云沙箱中，图中中文
也不会退化为方框（□）；本机已装中文字体时同样优先使用内置字体，保证跨环境一致。
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import pandas as pd

from englishread.analyzer import AnalysisResult, CEFR_ORDER

_BUNDLED_FONT = Path(__file__).resolve().parent / "assets" / "NotoSansSC-Regular-subset.ttf"


def _register_cjk_font() -> list[str]:
    """注册内置中文字体子集并返回字体回退链。"""
    families: list[str] = []
    if _BUNDLED_FONT.exists():
        try:
            font_manager.fontManager.addfont(str(_BUNDLED_FONT))
            families.append(font_manager.FontProperties(fname=str(_BUNDLED_FONT)).get_name())
        except Exception:  # pragma: no cover - 字体注册失败时回退到系统字体
            pass
    families.extend(["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"])
    return families


plt.rcParams["font.sans-serif"] = _register_cjk_font()
plt.rcParams["axes.unicode_minus"] = False

LEVEL_COLORS = ["#4caf82", "#7cc47a", "#f2c14e", "#f39c5b", "#e86f63", "#b6548c"]


def cefr_distribution_chart(result: AnalysisResult) -> plt.Figure:
    """CEFR 等级词汇占比柱状图（含未知词）。"""
    labels = list(CEFR_ORDER) + ["未知/待确认"]
    values = [result.vocabulary["level_percentages"][lvl] for lvl in CEFR_ORDER] + [result.vocabulary["unknown_percentage"]]
    colors = LEVEL_COLORS + ["#9aa5b1"]

    fig, ax = plt.subplots(figsize=(8, 3.2), dpi=130)
    bars = ax.bar(labels, values, color=colors, width=0.62)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.8, f"{value:.1f}%", ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("词形占比 (%)")
    ax.set_title("词汇 CEFR 等级分布（按词次统计）", fontsize=11, pad=10)
    ax.set_ylim(0, max(values + [10]) * 1.2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    fig.tight_layout()
    return fig


def coverage_chart(result: AnalysisResult) -> plt.Figure:
    """目标等级及以下词汇累计覆盖率曲线。"""
    cov = result.vocabulary["coverage_by_level"]
    df = pd.DataFrame({"等级": list(CEFR_ORDER), "累计覆盖率 (%)": [cov[lvl] for lvl in CEFR_ORDER]})
    fig, ax = plt.subplots(figsize=(8, 3.0), dpi=130)
    ax.plot(df["等级"], df["累计覆盖率 (%)"], marker="o", color="#1f4e79", linewidth=2.2)
    ax.axhline(95, color="#e86f63", linestyle="--", linewidth=1.2, label="95% 阅读理解参考线")
    ax.fill_between(df["等级"], df["累计覆盖率 (%)"], alpha=0.12, color="#2b7a9b")
    ax.set_ylim(0, 105)
    ax.set_ylabel("累计覆盖率 (%)")
    ax.set_title("目标等级及以下词汇累计覆盖率（未知词计入未覆盖）", fontsize=11, pad=10)
    ax.legend(frameon=False, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    fig.tight_layout()
    return fig
