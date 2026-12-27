# EnglishRead｜英语阅读文本难度评估与智能注释系统

*English Reading Text Difficulty Assessment and Intelligent Annotation System*

一个基于 Python + Streamlit 的真实可运行英语阅读辅助网站，面向英语教师与英语学习者。系统从词汇等级、词汇覆盖率、句长、句法复杂度与可读性指标出发，给出 **CEFR 近似等级（辅助估计，非官方测评）**，并根据用户选择的目标水平识别超纲词、生成生词注释与可下载的 Word 注释版阅读材料。

全部核心分析使用本地规则与公开词表完成，**不依赖收费 API**。

---

## 功能一览

- **文本输入**：粘贴英文文章、上传 TXT / DOCX（含表格）、清空、重新分析；空文本、中文文本、异常文件均有友好提示。
- **难度评估**：总词数、总句数、平均句长、平均单词长度、词汇多样性、词汇 CEFR 分布、实词等级均值、分级累计覆盖率、复杂句比例、从句比例、T-unit 数与 T-unit 平均长度（规则近似）、被动语态、Flesch Reading Ease / Flesch-Kincaid / Gunning Fog；四项加权给出 CEFR 近似等级并展示逐条判断依据与公式说明。
- **超目标词汇识别**：选择 A1–C2 目标水平，基于 91,008 条词形还原规则合并词形变化，同一词不同变形共享编号与注释；专有名词自动排除。
- **生词注释与点击查词**：原文高亮 + 上标编号，点击任一高亮词查看原形、音标、词性、中文释义、英文释义与英文例句；完整生词表支持 CSV 下载。
- **目标水平适配分析**：以覆盖率、超纲词负荷、复杂句比例等数据给出「适合独立阅读 / 需配合注释 / 不建议直接使用」结论、数据依据、教学建议与复杂句清单。
- **调整前后对比**：原文、教师调整后文本与调整后重新评估结果分区展示；前后强制同目标水平、同词库与同统计规则；覆盖率变化以「个百分点」呈现；对「有改善但未达标 / 改善与下降并存」给出剩余问题与量化依据；并核验核心实词、逻辑连接词与数字的字面保留度，展示计算公式、列出未按原形匹配到的核心实词，且明确「词汇未匹配不等于语义丢失，建议人工核查」。
- **Word 注释版材料导出**：原文高亮/编号 + 文末完整生词表（音标、词性、中文释义、英文例句）+ 待确认词表 + 来源与免责声明。

---

## 目录结构

```
EnglishRead/
├── app.py                          # Streamlit 主应用（7 个页面，含调整前后对比）
├── requirements.txt                # Python 依赖
├── LICENSE                         # 项目源代码 MIT 许可
├── README.md                       # 本文件
├── englishread/                    # 核心模块
│   ├── input_reader.py             # 文本输入、TXT/DOCX 读取与校验
│   ├── basic_stats.py              # 基础统计与原文位置偏移
│   ├── lexicon.py                  # 词形还原、CEFR 等级与词典查询
│   ├── analyzer.py                 # 词汇/句法/可读性分析与 CEFR 近似估计
│   ├── charts.py                   # Matplotlib 词汇分布与覆盖率图表
│   ├── annotator.py                # 超纲词筛选、原文高亮与生词表
│   ├── adaptation.py               # 目标水平适配分析与教学建议
│   ├── comparison.py               # 调整前后同口径对比、百分点变化与内容保留度核验
│   ├── exporter.py                 # Word 注释版材料导出
│   ├── assets/                     # 图表内置中文字体子集（Noto Sans SC，SIL OFL 1.1）及许可
│   └── components/highlight_reader/# 点击查词自定义组件
├── data/                           # 精简词库（可直接随仓库分发）
│   ├── cefr_lexicon.csv            # 85,772 条词性级 CEFR 等级
│   ├── dictionary.csv              # 62,387 条英汉词典条目
│   ├── lemmas.tsv                  # 91,008 条词形还原映射
│   └── raw/                        # 原始大文件（.gitignore，不提交）
├── scripts/
│   ├── build_data.py               # 从公开原始资源重建精简词库
│   └── download_nltk_data.py       # 下载 NLTK 语料
├── samples/                        # 三篇不同难度测试文本（A1 / B1 / C2）+ B1 保守简化对照文本
├── tests/                          # 41 个单元测试
├── docs/
│   ├── ACCEPTANCE_REPORT.md        # 最终验收报告（功能、架构、算法、测试、问题与结论）
│   ├── DATA_SOURCES.md             # 数据来源、构建方式与许可条件
│   ├── TEST_RESULTS.md             # 三篇测试文本实测结果与测试汇总
│   ├── DEPLOYMENT.md               # 本地、云端与公开部署方案
│   └── screenshots/                # 功能截图
└── output/                         # 示例导出文件
```

---

## 安装与运行

### 1. 环境要求

- Python 3.10+（已在 Python 3.13 验证）
- 首次运行需联网下载 NLTK 小型语料（约 12 MB）；之后可完全离线运行

### 2. 安装依赖

```bash
cd EnglishRead
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_nltk_data.py
```

### 3. 启动网站

```bash
streamlit run app.py
```

浏览器打开终端显示的地址（默认 `http://localhost:8501`）。

### 4. 运行测试

```bash
python -m unittest discover -s tests -v
```

当前 **41 个测试全部通过**（含句法精度与 T-unit 2 项、适配标签与未知词建议 2 项、调整前后对比与保留度 10 项），详见 `docs/TEST_RESULTS.md`。

---

## 使用流程

1. 进入「**文本分析**」：粘贴英文文章或上传 `.txt` / `.docx`，选择目标英语水平（A1–C2），点击「开始分析」。
2. 进入「**分析结果**」：查看 CEFR 近似等级、判断依据、统计指标、词汇分布图与可读性指标。
3. 进入「**注释阅读**」：阅读原文高亮版，点击橙色高亮词查看释义，浏览或下载完整生词表。
4. 进入「**适配建议**」：查看针对目标水平的覆盖率、超纲词负荷、教学建议与复杂句清单。
5. 进入「**调整前后对比**」：填写教师改写文本并重新评估，查看百分点变化、剩余问题依据与核心信息保留度。
6. 进入「**导出材料**」：生成并下载含高亮原文与文末生词表的 Word 注释版材料。

可使用 `samples/` 中的三篇测试文本快速验证：`01_a1_my_morning.txt`（A1）、`02_b1_school_trip.txt`（B1）、`03_c2_digital_memory.txt`（C2）。

---

## 方法与边界说明

- **CEFR 近似估计**：综合实词 CEFR 均值（42% 指标权重中的词汇部分）、B2+ 实词比例、95% 覆盖率所需等级、Flesch-Kincaid 年级、句长与复杂句比例、平均词长加权计算。它是教学选材的**辅助估计，不是官方 CEFR 测评或标准化考试成绩**。
- **未知词策略**：词库未收录或 `level=6.0` 低置信度词统一标为「未知/待确认」，不直接判为高等级词；覆盖率计算中将其计入未覆盖，偏保守但可解释。
- **多义词处理**：按词性优先匹配等级，同词不同词形按原形合并，保持标注一致。
- **例句来源**：英文例句来自 Word Atlas；未收录词显示「暂缺」，不生成虚构例句。
- **句法指标为规则近似**：从句/关系词标记要求其后（至逗号、分号或句末前）出现定式动词或情态动词，避免把 `After lunch` 的介词 after、`that day` 的指示代词 that 误判为从句；T-unit 按「每句 1 个 + 并列连词引导的独立分句」近似切分；从句比例 = 从句数 ÷（T-unit 数 + 从句数）。结果用于教学参考，不等同于人工句法标注。
- **保留度核验只做字面匹配**：核心实词保留率按原形匹配，同义替换或改述可能未匹配，因此系统不会断言「没有删减风险」，而是同时给出未匹配词清单与「建议人工核查」提示。
- **技术栈说明**：使用 NLTK（分句、词性标注、词形还原兜底）+ BNC 词形表，无需下载数百 MB 的 spaCy 模型；若后续需要更精确的依存句法分析，可在 `analyzer.py` 中可选接入 spaCy。

---

## 数据来源与许可

项目源代码采用 **MIT License**；随附数据来自公开、可追溯资源，详见 [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md)：

| 数据 | 来源 | 许可 |
|---|---|---|
| CEFR 等级与词频 | [Words-CEFR-Dataset](https://github.com/Maximax67/Words-CEFR-Dataset)（基于 CEFR-J / Google Ngrams） | MIT |
| 分级、IPA、中文释义、英文例句 | [Word Atlas（词光）](https://github.com/designfuchen/word-atlas) | CC BY 4.0（署名 Word Atlas contributors（词光）） |
| 英汉词典与词形还原表 | [ECDICT](https://github.com/skywind3000/ECDICT) | MIT |
| 分句 / POS / WordNet | NLTK / Princeton WordNet | Apache 2.0 / Princeton WordNet License |
| 图表中文字体（子集） | Noto Sans SC（Adobe / Google，随项目内置约 24 KB 子集） | SIL OFL 1.1（见 `englishread/assets/OFL.txt`） |

如需从原始资源重建精简词库，请将原始文件放入 `data/raw/` 后运行 `python scripts/build_data.py`。

---

## 在线体验与部署

- **公开部署版本**：https://englishread-assess.app.workbuddy.host/?sharecode=3ULX67XQ2T （2026-12-27 已重新发布为最终验收版并通过线上验收：7 个页面、含「调整前后对比」、T-unit / 从句比例与保留度人工核查提示，与本地最终代码一致；详见 `docs/DEPLOYMENT.md`）
- **最终验收报告**：[`docs/ACCEPTANCE_REPORT.md`](docs/ACCEPTANCE_REPORT.md)（功能、架构、数据许可、算法公式、测试结果、问题与结论）
- 本地、Streamlit Community Cloud、Docker、Hugging Face Spaces 与 Linux 服务器部署步骤见 [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)。
