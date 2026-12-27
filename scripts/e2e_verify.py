"""端到端功能验证与功能截图（Playwright）。

运行前先启动：streamlit run app.py --server.port 8501
运行：python scripts/e2e_verify.py
"""

from __future__ import annotations

import os
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "docs", "screenshots")
URL = os.environ.get("ENGLISHREAD_URL", "http://127.0.0.1:8501")
os.makedirs(SHOTS, exist_ok=True)


def _nav(page, label: str) -> None:
    page.locator('[data-testid="stSidebar"]').get_by_text(label, exact=True).click()
    time.sleep(0.6)


def _select_cefr(page, value: str) -> None:
    page.locator('[data-testid="stSelectbox"] button[aria-label="Open"]').first.click()
    page.get_by_role("option", name=value, exact=True).click()
    time.sleep(0.3)


def main() -> None:
    sample = open(os.path.join(ROOT, "samples", "02_b1_school_trip.txt"), encoding="utf-8").read()
    checks: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
        page = context.new_page()
        console_errors: list[str] = []
        page.on("pageerror", lambda err: console_errors.append(str(err)))

        page.goto(URL, wait_until="networkidle")
        page.get_by_text("EnglishRead｜英语阅读文本难度评估与智能注释系统", exact=True).first.wait_for(timeout=30000)
        assert "EnglishRead｜英语阅读文本难度评估与智能注释系统" in page.title(), f"页面标题未统一：{page.title()}"
        page.screenshot(path=os.path.join(SHOTS, "01_home.png"), full_page=True)
        checks.append("首页加载（统一名称与页面标题）")

        _nav(page, "文本分析")
        page.locator("textarea").fill(sample)
        time.sleep(0.5)
        _select_cefr(page, "A1")
        target_value = page.locator('[data-testid="stSelectbox"] input[role="combobox"]').first.input_value()
        assert target_value == "A1", f"目标水平未生效：{target_value}"
        page.get_by_role("button", name="开始分析").click()
        page.get_by_text("分析完成，请前往「分析结果」查看完整报告。").wait_for(timeout=30000)
        page.screenshot(path=os.path.join(SHOTS, "02_analysis.png"), full_page=True)
        checks.append("文本输入 + 目标水平选择 + 开始分析")

        _nav(page, "分析结果")
        page.get_by_text("CEFR 近似等级（辅助估计）").wait_for(timeout=30000)
        page.get_by_text("句法复杂度（规则近似）").wait_for(timeout=30000)
        results_text = page.locator('[data-testid="stMain"]').inner_text()
        assert "T-unit 平均长度" in results_text and "从句比例" in results_text, "结果页缺少 T-unit / 从句比例指标"
        assert "不是官方 CEFR 测评" in results_text, "缺少 CEFR 非官方声明"
        page.screenshot(path=os.path.join(SHOTS, "03_results.png"), full_page=True)
        checks.append("难度等级 / 统计指标（含 T-unit、从句比例）/ 分布图表")

        _nav(page, "注释阅读")
        page.get_by_text("完整生词表").wait_for(timeout=30000)
        time.sleep(1.2)
        iframe = page.locator('iframe[title*="englishread_highlight_reader"], iframe[src*="component"]').first
        iframe.wait_for(timeout=15000)
        frame = iframe.content_frame
        assert frame is not None, "无法获取高亮阅读组件 iframe"
        word = frame.locator(".er-word").first
        word.wait_for(timeout=15000)
        lemma = word.get_attribute("data-lemma")
        word.click()
        time.sleep(1.0)
        page.get_by_text(f"1. {lemma}", exact=False).first.wait_for(timeout=15000)
        page.get_by_text("点击查词", exact=True).scroll_into_view_if_needed()
        time.sleep(0.4)
        page.screenshot(path=os.path.join(SHOTS, "04_annotated.png"), full_page=True)
        checks.append(f"原文高亮点击查词（{lemma}）")

        _nav(page, "适配建议")
        page.get_by_text("数据依据").wait_for(timeout=30000)
        page.screenshot(path=os.path.join(SHOTS, "05_fit.png"), full_page=True)
        checks.append("目标水平适配分析")

        _nav(page, "调整前后对比")
        adjusted = open(os.path.join(ROOT, "samples", "02_b1_school_trip_adjusted.txt"), encoding="utf-8").read()
        page.get_by_text("1. 原文（来自「文本分析」页，未修改）").wait_for(timeout=30000)
        assert page.locator('[data-testid="stSelectbox"] input[role="combobox"]').first.input_value() == "A1"
        page.locator("textarea").nth(1).fill(adjusted)
        page.get_by_role("button", name="重新评估调整后文本").click()
        page.get_by_text("调整后有改善，但仍未达到推荐标准").first.wait_for(timeout=30000)
        # 远端部署时页面分片下发，等结论区与同口径说明渲染完再读取整页文本
        page.get_by_text("前后两次评估使用完全相同目标水平", exact=False).first.wait_for(timeout=30000)
        time.sleep(0.4)
        body = page.locator('[data-testid="stMain"]').inner_text()
        assert "+7.80 个百分点" in body, "覆盖率变化未以百分点呈现"
        assert "仍低于独立阅读 95% 参考线" in body, "缺少剩余问题判断依据"
        assert "完全相同目标水平 A1" in body, "缺少同口径说明"
        assert "建议人工核查" in body, "缺少语义保留的人工核查提示"
        assert "保留率是怎么算出来的（计算方式）" in body, "缺少保留率计算方式入口"
        assert "未在调整后文本按原形匹配到的词" in body, "缺少未匹配核心实词清单"
        assert "未检测到过度删减风险" not in body, "不应出现绝对化的『无删减风险』表述"
        page.get_by_text("5. 调整前后对比结论").scroll_into_view_if_needed()
        time.sleep(0.4)
        page.screenshot(path=os.path.join(SHOTS, "08_comparison_conclusion.png"), full_page=True)
        page.evaluate("() => { document.querySelectorAll('*').forEach(e => { if (e.scrollHeight > e.clientHeight + 100) e.scrollTop = e.scrollHeight; }); }")
        time.sleep(0.4)
        page.screenshot(path=os.path.join(SHOTS, "07_comparison.png"), full_page=True)
        checks.append("调整前后对比（百分点变化 + 剩余问题依据 + 内容保留度）")

        _nav(page, "导出材料")
        page.get_by_role("button", name="生成 Word 注释版材料").click()
        dl_btn = page.get_by_role("button", name="下载 Word 注释版材料（.docx）")
        dl_btn.wait_for(timeout=30000)
        with page.expect_download() as download_info:
            dl_btn.click()
        download = download_info.value
        saved = os.path.join(ROOT, "output", download.suggested_filename)
        os.makedirs(os.path.dirname(saved), exist_ok=True)
        download.save_as(saved)
        page.screenshot(path=os.path.join(SHOTS, "06_export.png"), full_page=True)
        checks.append(f"Word 导出下载（{os.path.basename(saved)}，{os.path.getsize(saved)} 字节）")

        # 测试清空按钮
        _nav(page, "文本分析")
        page.get_by_role("button", name="清空文本").click()
        time.sleep(0.5)
        assert page.locator("textarea").input_value() == "", "清空按钮未清空文本框"
        checks.append("清空文本按钮")

        browser.close()

    assert not console_errors, f"页面 JavaScript 错误：{console_errors}"
    print("E2E 验证通过：")
    for item in checks:
        print(" -", item)
    print("截图目录：", SHOTS)


if __name__ == "__main__":
    main()
